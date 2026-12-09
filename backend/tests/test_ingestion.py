"""
Tests for CSV parsing and QA knowledge-base ingestion behavior.
"""

from unittest.mock import MagicMock

from ingestion.load_qa import load_qa, read_qa_rows


def test_read_qa_rows_skips_incomplete_rows(tmp_path):
    """
    Ignore rows without both a question and answer.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answer\n"
        "Where is X?,X is here.\n"
        "Missing answer,\n"
        ",Missing question\n",
        encoding="utf-8",
    )

    rows = read_qa_rows(csv_path)

    assert rows == [("Where is X?", "X is here.")]


def test_load_qa_builds_documents_and_metadata(tmp_path):
    """
    Build document, metadata, and ID lists for retriever upserts.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answer\n"
        "Where is X?,X is here.\n"
        "Where is Y?,Y is here.\n",
        encoding="utf-8",
    )

    retriever = MagicMock()

    count = load_qa(csv_path, retriever, reset=True, batch_size=1)

    assert count == 2
    retriever.reset.assert_called_once()
    retriever.add_documents.assert_called_once()

    args = retriever.add_documents.call_args.args
    assert args[0] == ["Where is X?", "Where is Y?"]
    assert args[1] == [
        {"question": "Where is X?", "answer": "X is here.", "source": "qa.csv"},
        {"question": "Where is Y?", "answer": "Y is here.", "source": "qa.csv"},
    ]
    assert args[2] == ["qa-0", "qa-1"]
    assert retriever.add_documents.call_args.kwargs == {"batch_size": 1}


def test_load_qa_returns_zero_for_empty_csv(tmp_path):
    """
    Avoid calling the retriever when the CSV contains no usable rows.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\n", encoding="utf-8")

    retriever = MagicMock()

    assert load_qa(csv_path, retriever) == 0
    retriever.add_documents.assert_not_called()
