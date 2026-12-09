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


def read_qa_rows(csv_path: Path) -> list[tuple[str, str]]:
    """
    Read valid question/answer pairs from a CSV file.
    """
    rows: list[tuple[str, str]] = []

    with csv_path.open(mode="r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            question = (row.get("question") or "").strip()
            answer = (row.get("answer") or "").strip()

            if question and answer:
                rows.append((question, answer))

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
    rows = read_qa_rows(Path(csv_path))

    if not rows:
        return 0

    if reset:
        retriever.reset()

    documents = [question for question, _ in rows]
    metadatas = [
        {
            "question": question,
            "answer": answer,
            "source": "qa.csv",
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


def main(argv: list[str] | None = None) -> int:
    """
    Parse command-line arguments and run knowledge-base ingestion.
    """
    parser = argparse.ArgumentParser(
        description="Load question/answer pairs into the Chroma collection."
    )
    parser.add_argument(
        "--csv",
        default=str(DEFAULT_CSV),
        help="Path to a CSV file with 'question' and 'answer' columns.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the existing collection before loading.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=256,
        help="Number of rows upserted per batch.",
    )
    args = parser.parse_args(argv)

    csv_path = Path(args.csv)

    if not csv_path.exists():
        parser.error(f"CSV file not found: {csv_path}")

    retriever = RetrieverService()
    count = load_qa(
        csv_path,
        retriever,
        reset=args.reset,
        batch_size=args.batch_size,
    )

    print(
        f"Loaded {count} QA pairs into "
        f"'{retriever.collection.name}'."
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
