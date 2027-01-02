"""
Tests for the Chroma Q&A record schema and CSV/metadata conversion.
"""

import json
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from ingestion.load_qa import CSVFormatError, load_qa, read_qa_rows
from service.qa_schema import QARecord
from service.routes import build_references, format_context


def test_qa_record_requires_question_and_answers():
    """
    Reject records missing either mandatory text field.
    """
    with pytest.raises(ValidationError):
        QARecord(question="", answers="Jawaban.")
    with pytest.raises(ValidationError):
        QARecord(question="Pertanyaan?", answers="   ")


def test_qa_record_optional_image_and_multiple_links():
    """
    Accept one external image string and a list of reference links.
    """
    record = QARecord(
        question="Di mana ruang podcast?",
        answers="Lantai 1.",
        image="https://cdn.undip.ac.id/podcast.jpg",
        link=[
            "https://perpustakaan.undip.ac.id/podcast",
            "https://perpustakaan.undip.ac.id/lantai-1",
        ],
    )

    assert record.image == "https://cdn.undip.ac.id/podcast.jpg"
    assert len(record.link) == 2
    assert record.to_chroma_metadata() == {
        "question": "Di mana ruang podcast?",
        "answers": "Lantai 1.",
        "image": "https://cdn.undip.ac.id/podcast.jpg",
        "link": json.dumps(record.link, ensure_ascii=False),
    }


def test_qa_record_from_chroma_metadata_reads_legacy_answer():
    """
    Tolerate the previous `answer` metadata key in existing collections.
    """
    record = QARecord.from_chroma_metadata(
        "Where is X?",
        {"answer": "X is here.", "source": "qa.csv"},
    )

    assert record.answers == "X is here."
    assert record.image is None
    assert record.link == []
    assert record.source == "qa.csv"


def test_qa_record_round_trip_through_chroma_metadata():
    """
    Preserve question, answers, image, and links across metadata serialization.
    """
    record = QARecord(
        question="Q?",
        answers="A.",
        image="https://example.org/one.jpg",
        link=["https://example.org/1", "https://example.org/2"],
        source="qa.csv",
    )

    restored = QARecord.from_chroma_metadata(
        record.question,
        record.to_chroma_metadata(),
    )

    assert restored == record


def test_read_qa_rows_parses_optional_columns(tmp_path):
    """
    Parse image and pipe-separated links from the new CSV columns.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answers,image,link\n"
        "Q1?,A1.,https://example.org/a.jpg,https://example.org/1|https://example.org/2\n"
        "Q2?,A2.,,\n",
        encoding="utf-8",
    )

    rows = read_qa_rows(csv_path)

    assert len(rows) == 2
    assert rows[0].image == "https://example.org/a.jpg"
    assert rows[0].link == [
        "https://example.org/1",
        "https://example.org/2",
    ]
    assert rows[1].image is None
    assert rows[1].link == []


def test_read_qa_rows_accepts_legacy_answer_column(tmp_path):
    """
    Keep existing CSVs with an `answer` column working without changes.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answer\nQ1?,A1.\n",
        encoding="utf-8",
    )

    rows = read_qa_rows(csv_path)

    assert [(r.question, r.answers) for r in rows] == [("Q1?", "A1.")]


def test_load_qa_stores_new_metadata_without_none_values(tmp_path):
    """
    Chroma metadata never receives None for absent optional fields.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answers,image,link\n"
        "Q1?,A1.,https://example.org/a.jpg,https://example.org/1|https://example.org/2\n"
        "Q2?,A2.,,\n",
        encoding="utf-8",
    )

    retriever = MagicMock()
    assert load_qa(csv_path, retriever, reset=True) == 2

    metadatas = retriever.add_documents.call_args.args[1]
    assert metadatas[0]["question"] == "Q1?"
    assert metadatas[0]["answers"] == "A1."
    assert metadatas[0]["source"] == "qa.csv"
    assert metadatas[0]["image"] == "https://example.org/a.jpg"
    assert metadatas[0]["link"] == json.dumps(
        ["https://example.org/1", "https://example.org/2"]
    )
    assert metadatas[0]["created_at"] == metadatas[0]["updated_at"]
    assert metadatas[0]["created_at"]
    assert metadatas[1]["question"] == "Q2?"
    assert metadatas[1]["answers"] == "A2."
    assert metadatas[1]["source"] == "qa.csv"
    assert metadatas[1]["created_at"] == metadatas[1]["updated_at"]
    assert "image" not in metadatas[1]
    assert "link" not in metadatas[1]


def test_build_references_and_context_expose_image_and_links():
    """
    Return optional image and links in references and keep prompt context intact.
    """
    results = [
        {
            "document": "Q1?",
            "metadata": {
                "question": "Q1?",
                "answers": "A1.",
                "source": "qa.csv",
                "image": "https://example.org/a.jpg",
                "link": json.dumps(["https://example.org/1"]),
            },
        }
    ]

    references = build_references(results)
    assert references[0].answer == "A1."
    assert references[0].image == "https://example.org/a.jpg"
    assert references[0].link == ["https://example.org/1"]
    assert format_context(results) == "Pertanyaan: Q1?\nJawaban: A1."


def test_read_qa_rows_rejects_invalid_link_json(tmp_path):
    """
    Report malformed JSON in the link column as a CSV format error.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        'question,answers,image,link\nQ1?,A1.,,"[broken"\n',
        encoding="utf-8",
    )

    with pytest.raises(CSVFormatError, match="Baris data tidak valid"):
        read_qa_rows(csv_path)


def test_read_qa_rows_normalizes_local_image_filename(tmp_path):
    """A bare CSV image filename maps to the public /api/images URL."""
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text(
        "question,answers,image,link\n"
        "Q1?,A1.,podcast.jpg,\n"
        "Q2?,A2.,/api/images/room.jpg,\n"
        "Q3?,A3.,https://example.org/remote.jpg,\n",
        encoding="utf-8",
    )

    rows = read_qa_rows(csv_path)

    assert [row.image for row in rows] == [
        "/api/images/podcast.jpg",
        "/api/images/room.jpg",
        "https://example.org/remote.jpg",
    ]
