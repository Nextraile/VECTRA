"""
Command-line ingestion utility for question-and-answer knowledge data.

This module reads a CSV, filters incomplete rows, converts entries into Chroma
documents and metadata, and optionally resets the existing collection first.
"""

import argparse
import csv
from pathlib import Path

from common.config import BACKEND_DIR
from service.retriever import RetrieverService

DEFAULT_CSV = BACKEND_DIR / "data" / "qa.csv"
REQUIRED_COLUMNS = ("question", "answer")


class CSVFormatError(ValueError):
    """
    Raised when the QA CSV cannot be read or does not match its schema.
    """


def read_qa_rows(csv_path: Path) -> list[tuple[str, str]]:
    """
    Read valid question/answer pairs from a CSV file.
    """
    rows: list[tuple[str, str]] = []

    try:
        with csv_path.open(mode="r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, strict=True)

            if reader.fieldnames is None:
                raise CSVFormatError(
                    "Berkas CSV harus memiliki kolom 'question' dan 'answer'."
                )

            missing_columns = [
                column
                for column in REQUIRED_COLUMNS
                if column not in reader.fieldnames
            ]

            if missing_columns:
                raise CSVFormatError(
                    "Berkas CSV harus memiliki kolom 'question' dan 'answer'."
                )

            saw_rows = False

            for row in reader:
                saw_rows = True
                question = (row.get("question") or "").strip()
                answer = (row.get("answer") or "").strip()

                if question and answer:
                    rows.append((question, answer))
    except UnicodeDecodeError as exc:
        raise CSVFormatError(
            f"Berkas CSV bukan UTF-8 yang valid: {csv_path}."
        ) from exc
    except csv.Error as exc:
        raise CSVFormatError(
            f"Format berkas CSV tidak valid: {csv_path}."
        ) from exc
    except OSError as exc:
        raise CSVFormatError(
            f"Gagal membaca berkas CSV: {csv_path}."
        ) from exc

    # A header-only CSV is the documented way to clear the collection. A CSV
    # with data rows but no usable pairs is almost certainly a mistake, so
    # fail before the caller can reset and silently lose the existing data.
    if saw_rows and not rows:
        raise CSVFormatError(
            "Berkas CSV tidak memiliki baris yang lengkap dengan kolom "
            "'question' dan 'answer'."
        )

    return rows


def load_qa(
    csv_path: Path | str,
    retriever: RetrieverService,
    reset: bool = False,
    batch_size: int = 256,
) -> int:
    """
    Load QA rows into the retriever collection and report the number loaded.
    """
    if batch_size < 1:
        raise ValueError("batch_size harus lebih besar dari nol.")

    rows = read_qa_rows(Path(csv_path))

    # Reset before the empty check so a valid header-only CSV clears old data.
    if reset:
        retriever.reset()

    if not rows:
        return 0

    documents = [question for question, _ in rows]
    source = Path(csv_path).name
    metadatas = [
        {
            "question": question,
            "answer": answer,
            "source": source,
        }
        for question, answer in rows
    ]
    ids = [f"qa-{index}" for index in range(len(rows))]

    retriever.add_documents(
        documents,
        metadatas,
        ids,
        batch_size=batch_size,
    )

    return len(rows)


def _positive_int(value: str) -> int:
    """
    Parse a strictly positive integer for argparse.
    """
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "nilai harus berupa bilangan bulat"
        ) from exc

    if parsed < 1:
        raise argparse.ArgumentTypeError("nilai harus lebih besar dari nol")

    return parsed


def main(argv: list[str] | None = None) -> int:
    """
    Parse command-line arguments and run knowledge-base ingestion.
    """
    parser = argparse.ArgumentParser(
        description="Muat pasangan pertanyaan/jawaban ke koleksi Chroma."
    )
    parser.add_argument(
        "--csv",
        default=str(DEFAULT_CSV),
        help="Lokasi berkas CSV dengan kolom 'question' dan 'answer'.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Hapus koleksi sebelum memuat; hanya CSV header-only yang "
            "mengosongkan koleksi. CSV malformed tidak menghapus data."
        ),
    )
    parser.add_argument(
        "--batch-size",
        type=_positive_int,
        default=256,
        help="Jumlah baris yang dimuat per batch.",
    )
    args = parser.parse_args(argv)

    csv_path = Path(args.csv)

    if not csv_path.exists():
        parser.error(f"Berkas CSV tidak ditemukan: {csv_path}")

    retriever = RetrieverService(validate_embedding_model=not args.reset)

    try:
        count = load_qa(
            csv_path,
            retriever,
            reset=args.reset,
            batch_size=args.batch_size,
        )
    except CSVFormatError as error:
        parser.error(str(error))
    except (OSError, UnicodeDecodeError) as error:
        parser.error(f"Gagal membaca berkas CSV: {error}")

    print(
        f"Berhasil memuat {count} pasangan tanya-jawab ke "
        f"'{retriever.collection.name}'."
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
