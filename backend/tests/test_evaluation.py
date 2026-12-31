"""
Tests for the retrieval evaluation dataset and metric helpers.
"""

import json
from unittest.mock import MagicMock

import pytest

from common.config import BACKEND_DIR
from evaluation import evaluate_retrieval as evaluator
from evaluation.evaluate_retrieval import (
    DEFAULT_QUERIES,
    EvalEntry,
    QueryOutcome,
    best_expected_distance,
    build_retriever,
    format_ranking_metrics,
    load_entries,
    main,
    off_topic_details,
    parse_thresholds,
    rank_first_hit,
    resolve_entries,
    summarize,
    threshold_table,
)
from ingestion.load_qa import DEFAULT_CSV, read_qa_rows
from service.qa_schema import QARecord


def test_evaluation_dataset_resolves_against_qa_csv():
    """
    Every expected question must exist in the shipped QA corpus.
    """
    rows = read_qa_rows(DEFAULT_CSV)
    entries = resolve_entries(load_entries(DEFAULT_QUERIES), rows)

    assert len(entries) == 48

    off_topic = [
        entry
        for entry in entries
        if entry.expected_behavior == "refuse"
    ]

    assert len(off_topic) == 5
    assert all(not entry.expected_questions for entry in off_topic)
    assert all(
        entry.expected_questions and entry.expected_ids
        for entry in entries
        if entry.expected_behavior == "answer"
    )
    assert "multilingual" in {entry.category for entry in entries}


def test_evaluation_queries_file_lives_under_backend():
    """
    Keep the default query path inside the backend package.
    """
    assert DEFAULT_QUERIES == (
        BACKEND_DIR / "evaluation" / "retrieval_queries.json"
    )
    assert DEFAULT_CSV == BACKEND_DIR / "data" / "qa.csv"


def test_rank_first_hit_returns_one_based_rank():
    """
    Rank the first expected document and ignore other results.
    """
    expected = frozenset({"Di mana ruang podcast?"})

    assert rank_first_hit(("other", "Di mana ruang podcast?"), expected) == 2
    assert rank_first_hit(("other",), expected) is None


def test_best_expected_distance_uses_closest_match():
    """
    Pick the smallest distance among acceptable retrieved documents.
    """
    retrieved = ("other", "expected-a", "expected-b")
    distances = (0.9, 0.5, 0.2)
    expected = frozenset({"expected-a", "expected-b"})

    assert best_expected_distance(distances, retrieved, expected) == 0.2
    assert best_expected_distance((0.9,), ("other",), expected) is None


def test_off_topic_details_keeps_first_result_when_distances_tie():
    """
    Preserve retrieval rank when tied distances have different documents.
    """
    outcome = _outcome(
        "off-topic",
        frozenset(),
        None,
        None,
        (0.5, 0.5),
        ("z-first-ranked", "a-second-ranked"),
        expected_behavior="refuse",
    )

    details = off_topic_details([outcome], threshold=0.6)

    assert details[0]["nearest_document"] == "z-first-ranked"


def test_format_ranking_metrics_returns_formatted_data():
    """
    Format ranking statistics as a string without printing to stdout.
    """
    summary = {
        "mrr": 0.75,
        "recall": {1: 0.5, 2: 1.0},
        "mean_expected_distance": 0.2,
        "median_expected_distance": 0.15,
    }

    assert format_ranking_metrics(summary) == (
        "Metrik peringkat\n"
        "  MRR: 0.750\n"
        "  recall@1: 0.500\n"
        "  recall@2: 1.000\n"
        "  rata-rata jarak dokumen yang diharapkan: 0.200\n"
        "  median jarak dokumen yang diharapkan: 0.150"
    )


def _outcome(
    query: str,
    expected: frozenset[str],
    rank: int | None,
    best_distance: float | None,
    distances: tuple[float, ...],
    retrieved: tuple[str, ...],
    category: str = "test",
    expected_behavior: str = "answer",
) -> QueryOutcome:
    """
    Build a query outcome for metric tests.
    """
    return QueryOutcome(
        query=query,
        category=category,
        expected_behavior=expected_behavior,
        expected_questions=expected,
        first_hit_rank=rank,
        best_expected_distance=best_distance,
        distances=distances,
        retrieved=retrieved,
    )


def test_summarize_excludes_off_topic_from_ranking_metrics():
    """
    Compute recall and MRR from answerable queries only.
    """
    expected = frozenset({"expected"})
    outcomes = [
        _outcome("hit", expected, 1, 0.1, (0.1, 0.8), ("expected", "x")),
        _outcome("miss", expected, None, None, (0.7, 0.8), ("x", "y")),
        _outcome(
            "off-topic",
            frozenset(),
            None,
            None,
            (0.9,),
            ("z",),
            expected_behavior="refuse",
        ),
    ]

    summary = summarize(outcomes, top_k=2)

    assert summary["answerable"] == 2
    assert summary["off_topic"] == 1
    assert summary["recall"] == {1: 0.5, 2: 0.5}
    assert summary["mrr"] == 0.5
    assert summary["misses"] == ["miss"]


def test_threshold_table_reports_kept_hits_and_blocked_off_topic():
    """
    Sweep cutoffs against answerable and off-topic queries.
    """
    expected = frozenset({"expected"})
    outcomes = [
        _outcome("hit", expected, 1, 0.1, (0.1, 0.8), ("expected", "x")),
        _outcome("miss", expected, None, None, (0.7, 0.8), ("x", "y")),
        _outcome(
            "off-topic",
            frozenset(),
            None,
            None,
            (0.7,),
            ("z",),
            expected_behavior="refuse",
        ),
    ]

    rows = threshold_table(outcomes, (0.6, 0.75))

    assert rows[0] == {
        "threshold": 0.6,
        "expected_kept": 0.5,
        "off_topic_blocked": 1.0,
    }
    assert rows[1] == {
        "threshold": 0.75,
        "expected_kept": 0.5,
        "off_topic_blocked": 0.0,
    }


def test_parse_thresholds_sorts_and_validates_range():
    """
    Parse a comma-separated threshold list into a sorted tuple.
    """
    assert parse_thresholds("0.7, 0.4,0.6,0.6") == (0.4, 0.6, 0.7)

    for invalid in ("", "abc", "-0.1", "2.1", "nan", "inf"):
        with pytest.raises(ValueError):
            parse_thresholds(invalid)


def test_load_entries_reports_invalid_json_in_indonesian(tmp_path):
    """
    Replace JSON decoder diagnostics with a localized validation error.
    """
    path = tmp_path / "queries.json"
    path.write_text("{", encoding="utf-8")

    with pytest.raises(ValueError, match="Format JSON berkas evaluasi"):
        load_entries(path)


def test_build_retriever_removes_temp_directory_on_failure(
    tmp_path,
    monkeypatch,
):
    """
    Clean up the temporary collection if document ingestion fails.
    """
    temp_dir = tmp_path / "vectra-eval-temp"
    temp_dir.mkdir()
    monkeypatch.setattr(
        evaluator.tempfile,
        "mkdtemp",
        lambda **_kwargs: str(temp_dir),
    )

    failing_retriever = MagicMock()
    failing_retriever.add_documents.side_effect = RuntimeError("failed")
    monkeypatch.setattr(
        evaluator,
        "RetrieverService",
        lambda **_kwargs: failing_retriever,
    )

    with pytest.raises(RuntimeError, match="failed"):
        build_retriever(
            [QARecord(question="pertanyaan", answers="jawaban")],
            evaluator.settings,
        )

    assert not temp_dir.exists()


def test_evaluation_cli_reports_invalid_json_without_traceback(
    tmp_path,
    capsys,
):
    """
    Turn malformed query JSON into a localized argparse error.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\nQ?,A.\n", encoding="utf-8")
    queries_path = tmp_path / "queries.json"
    queries_path.write_text("{", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        main(["--csv", str(csv_path), "--queries", str(queries_path)])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "Format JSON berkas evaluasi tidak valid" in error
    assert "Traceback" not in error


def test_evaluation_cli_creates_output_parent_directory(
    tmp_path,
    monkeypatch,
):
    """
    Write JSON reports when the requested parent directory is missing.
    """
    csv_path = tmp_path / "qa.csv"
    csv_path.write_text("question,answer\nQ?,A.\n", encoding="utf-8")
    queries_path = _write_queries(
        tmp_path,
        [{"query": "Q?", "expected_questions": ["Q?"]}],
    )
    output_path = tmp_path / "new" / "nested" / "report.json"
    monkeypatch.setattr(
        evaluator,
        "run_model",
        lambda *_args: {"model": "test"},
    )

    assert main(
        [
            "--csv",
            str(csv_path),
            "--queries",
            str(queries_path),
            "--models",
            "test-model",
            "--output",
            str(output_path),
        ]
    ) == 0

    assert json.loads(output_path.read_text(encoding="utf-8")) == {
        "test-model": {"model": "test"}
    }


def test_resolve_entries_rejects_unknown_expected_question():
    """
    Fail fast when the evaluation set references a question not in the corpus.
    """
    entries = [
        EvalEntry(
            query="unknown",
            expected_questions=("Tidak ada di korpus?",),
            expected_ids=(),
            category="test",
            expected_behavior="answer",
        )
    ]

    with pytest.raises(ValueError, match="Tidak ada di korpus"):
        resolve_entries(
            entries,
            [QARecord(question="Di mana ruang podcast?", answers="Lantai 1.")],
        )


def _write_queries(tmp_path, entries):
    """
    Write a temporary evaluation file.
    """
    path = tmp_path / "queries.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def test_load_entries_infers_expected_behavior(tmp_path):
    """
    Derive answer/refuse behavior when the field is omitted.
    """
    answerable = {
        "query": "Di mana ruang podcast?",
        "expected_questions": ["Di mana ruang podcast?"],
        "category": "location",
    }
    off_topic = {
        "query": "Apa resep rendang?",
        "expected_questions": [],
        "category": "off_topic",
    }

    entries = load_entries(
        _write_queries(tmp_path, [answerable, off_topic])
    )

    assert entries[0].expected_behavior == "answer"
    assert entries[1].expected_behavior == "refuse"


def test_load_entries_rejects_contradictory_behavior(tmp_path):
    """
    Expected behavior must match the presence of expected documents.
    """
    answerable = {
        "query": "Di mana ruang podcast?",
        "expected_questions": ["Di mana ruang podcast?"],
        "category": "location",
    }
    off_topic = {
        "query": "Apa resep rendang?",
        "expected_questions": [],
        "category": "off_topic",
    }

    invalid = [
        {**answerable, "expected_behavior": "refuse"},
        {**off_topic, "expected_behavior": "answer"},
        {**off_topic, "expected_behavior": "abaikan"},
    ]

    for entry in invalid:
        with pytest.raises(ValueError):
            load_entries(_write_queries(tmp_path, [entry]))


def test_off_topic_details_reports_gate_status():
    """
    Mark out-of-scope queries as refused or passed through to the LLM.
    """
    outcomes = [
        _outcome(
            "refused",
            frozenset(),
            None,
            None,
            (0.9, 0.8),
            ("x", "y"),
            expected_behavior="refuse",
        ),
        _outcome(
            "passes",
            frozenset(),
            None,
            None,
            (0.4,),
            ("z",),
            expected_behavior="refuse",
        ),
        _outcome("answer", frozenset({"e"}), 1, 0.1, (0.1,), ("e",)),
    ]

    details = off_topic_details(outcomes, 0.6)

    assert [row["query"] for row in details] == ["refused", "passes"]
    assert details[0]["nearest_distance"] == 0.8
    assert details[0]["nearest_document"] == "y"
    assert details[0]["refused"] is True
    assert details[1]["nearest_distance"] == 0.4
    assert details[1]["refused"] is False
