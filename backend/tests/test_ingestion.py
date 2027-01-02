"""
Tests for CSV parsing and QA knowledge-base ingestion behavior.
"""

from unittest.mock import MagicMock

import pytest

from ingestion.load_qa import CSVFormatError, load_qa, main, read_qa_rows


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

    assert [(row.question, row.answers) for row in rows] == [
        ("Where is X?", "X is here.")
    ]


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
    for index, (question, answers) in enumerate(
        [("Where is X?", "X is here."), ("Where is Y?", "Y is here.")]
    ):
        metadata = args[1][index]
        assert metadata["question"] == question
        assert metadata["answers"] == answers
        assert metadata["source"] == "qa.csv"
        assert metadata["created_at"] == metadata["updated_at"]
        assert metadata["created_at"]
    assert len(args[2]) == 2
    assert len(set(args[2])) == 2
    assert all(
        __import__("uuid").UUID(value).version == 4
        for value in args[2]
    )
    assert retriever.add_documents.call_args.kwargs == {"batch_size": 1}


def test_load_qa_uses_csv_filename_as_source(tmp_path):
    """
    Derive the metadata source from the actual CSV filename, not a fixed value.
    """
    csv_path = tmp_path / "library_qa.csv"
    csv_path.write_text(
        "question,answer\n"
        "Where is X?,X is here.\n",
        encoding="utf-8",
    )

    retriever = MagicMock()

    load_qa(csv_path, retriever)

    metadatas = retriever.add_documents.call_args.args[1]
    assert metadatas[0]["source"] == "library_qa.csv"


def test_load_qa_returns_zero_for_empty_csv(tmp_path):
    """
    Avoid calling the retriever when the CSV contains no usable rows.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\n", encoding="utf-8")

    retriever = MagicMock()

    assert load_qa(csv_path, retriever) == 0
    retriever.reset.assert_not_called()
    retriever.add_documents.assert_not_called()


def test_load_qa_resets_on_empty_csv_when_requested(tmp_path):
    """
    Clear stale data when --reset is requested even if the CSV is empty.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\n", encoding="utf-8")

    retriever = MagicMock()

    assert load_qa(csv_path, retriever, reset=True) == 0
    retriever.reset.assert_called_once()
    retriever.add_documents.assert_not_called()


def test_read_qa_rows_rejects_missing_columns(tmp_path):
    """
    Fail loudly when the CSV header does not match the expected schema.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "pertanyaan,jawaban\nWhere is X?,X is here.\n",
        encoding="utf-8",
    )

    with pytest.raises(CSVFormatError, match="kolom 'question' dan 'answers'"):
        read_qa_rows(csv_path)


def test_read_qa_rows_rejects_invalid_utf8(tmp_path):
    """
    Report invalid CSV encoding with a localized format error.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_bytes(b"question,answer\n\xff,\xfe\n")

    with pytest.raises(CSVFormatError, match="bukan UTF-8 yang valid"):
        read_qa_rows(csv_path)


def test_read_qa_rows_rejects_malformed_csv(tmp_path):
    """
    Reject malformed quoting instead of silently accepting it.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        'question,answer\n"pertanyaan tanpa penutup,jawaban\n',
        encoding="utf-8",
    )

    with pytest.raises(CSVFormatError, match="Format berkas CSV tidak valid"):
        read_qa_rows(csv_path)


def test_cli_reports_malformed_csv_in_indonesian(tmp_path, capsys, monkeypatch):
    """
    Convert CSV parser failures to localized argparse errors.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        'question,answer\n"pertanyaan tanpa penutup,jawaban\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "ingestion.load_qa.RetrieverService",
        lambda **_kwargs: MagicMock(),
    )

    with pytest.raises(SystemExit) as exc_info:
        main(["--csv", str(csv_path)])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "Format berkas CSV tidak valid" in error
    assert "Traceback" not in error


def test_load_qa_rejects_malformed_header_before_reset(tmp_path):
    """
    Never reset the collection when the CSV header is malformed.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "pertanyaan,jawaban\nWhere is X?,X is here.\n",
        encoding="utf-8",
    )

    retriever = MagicMock()

    with pytest.raises(CSVFormatError):
        load_qa(csv_path, retriever, reset=True)

    retriever.reset.assert_not_called()
    retriever.add_documents.assert_not_called()


def test_load_qa_rejects_non_positive_batch_size_before_side_effects(tmp_path):
    """
    Validate batch size before reading/resetting or calling the retriever.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\nQ?,A.\n", encoding="utf-8")
    retriever = MagicMock()

    with pytest.raises(ValueError, match="batch_size harus lebih besar dari nol"):
        load_qa(csv_path, retriever, reset=True, batch_size=0)

    retriever.reset.assert_not_called()
    retriever.add_documents.assert_not_called()


def test_load_qa_rejects_csv_with_no_complete_rows(tmp_path):
    """
    Preserve the existing collection when --reset input has no usable pairs.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answer\nMissing answer,\n,Missing question\n",
        encoding="utf-8",
    )

    retriever = MagicMock()

    with pytest.raises(CSVFormatError):
        load_qa(csv_path, retriever, reset=True)

    assert retriever.mock_calls == []


def test_load_qa_rejects_headerless_csv_before_reset(tmp_path):
    """
    Require a header so only an intentional header-only CSV clears data.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("", encoding="utf-8")
    retriever = MagicMock()

    with pytest.raises(CSVFormatError, match="harus memiliki kolom"):
        load_qa(csv_path, retriever, reset=True)

    assert retriever.mock_calls == []


def test_cli_rejects_non_positive_batch_size(tmp_path, capsys):
    """
    Reject --batch-size values below one with an Indonesian message.
    """
    with pytest.raises(SystemExit) as exc_info:
        main(
            [
                "--csv",
                str(tmp_path / "qa.csv"),
                "--batch-size",
                "0",
            ]
        )

    assert exc_info.value.code == 2
    assert "lebih besar dari nol" in capsys.readouterr().err


def test_cli_reports_missing_csv_in_indonesian(tmp_path, capsys):
    """
    Report a missing input file with an Indonesian message.
    """
    missing = tmp_path / "missing.csv"

    with pytest.raises(SystemExit) as exc_info:
        main(["--csv", str(missing)])

    assert exc_info.value.code == 2
    assert "tidak ditemukan" in capsys.readouterr().err
