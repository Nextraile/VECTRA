"""
Command-line ingestion utility for question-and-answer knowledge data.

This module reads a CSV, validates Q&A records, converts entries into Chroma
documents and metadata, and optionally resets the existing collection first.
"""

import argparse
import csv
import uuid
from pathlib import Path

from common.config import BACKEND_DIR
from service.qa_schema import QARecord
from service.retriever import RetrieverService

DEFAULT_CSV = BACKEND_DIR / "data" / "qa.csv"
REQUIRED_COLUMNS = ("question",)


class CSVFormatError(ValueError):
    """
    Raised when the QA CSV cannot be read or does not match its schema.
    """


def read_qa_rows(csv_path: Path) -> list[QARecord]:
    """
    Read valid Q&A records from a CSV file.
    """
    rows: list[QARecord] = []

    try:
        with csv_path.open(mode="r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, strict=True)

            if reader.fieldnames is None:
                raise CSVFormatError(
                    "Berkas CSV harus memiliki kolom 'question' dan 'answers'."
                )

            missing_columns = [
                column
                for column in REQUIRED_COLUMNS
                if column not in reader.fieldnames
            ]
            has_answers = any(
                column in reader.fieldnames for column in ("answers", "answer")
            )

            if missing_columns or not has_answers:
                raise CSVFormatError(
                    "Berkas CSV harus memiliki kolom 'question' dan 'answers'."
                )

            saw_rows = False

            for row in reader:
                saw_rows = True
                try:
                    record = QARecord.from_csv_row(
                        row, source=csv_path.name
                    )
                except ValueError as exc:
                    raise CSVFormatError(
                        f"Baris data tidak valid: {exc}"
                    ) from exc

                if record is not None:
                    rows.append(record)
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
            "'question' dan 'answers'."
        )

    return rows


def load_qa(
    csv_path: Path | str,
    retriever: RetrieverService,
    reset: bool = False,
    batch_size: int = 256,
) -> int:
    """
    Load QA records into the retriever collection and report the number loaded.
    """
    if batch_size < 1:
        raise ValueError("batch_size harus lebih besar dari nol.")

    rows = read_qa_rows(Path(csv_path))

    # Reset before the empty check so a valid header-only CSV clears old data.
    if reset:
        retriever.reset()

    if not rows:
        return 0

    documents = [record.question for record in rows]
    metadatas = [record.to_chroma_metadata() for record in rows]
    ids = [str(uuid.uuid4()) for _ in rows]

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
        description="Muat data tanya-jawab ke koleksi Chroma."
    )
    parser.add_argument(
        "--csv",
        default=str(DEFAULT_CSV),
        help=(
            "Lokasi berkas CSV dengan kolom 'question' dan 'answers', "
            "serta kolom opsional 'image' dan 'link'."
        ),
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
