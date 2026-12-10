"""
Evaluate retrieval quality against a manually verified query set.

The script builds a temporary Chroma collection from ``qa.csv``, runs the
evaluation queries, and reports recall@k, MRR, and distance-threshold behavior.
It never reads or modifies the persistent ``data/chroma`` collection.
"""

import argparse
import json
import math
import shutil
import statistics
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from common.config import (
    BACKEND_DIR,
    MAX_RETRIEVAL_DISTANCE,
    Settings,
    settings,
)
from ingestion.load_qa import DEFAULT_CSV, CSVFormatError, read_qa_rows
from service.retriever import RetrieverService

DEFAULT_QUERIES = BACKEND_DIR / "evaluation" / "retrieval_queries.json"
DEFAULT_THRESHOLDS = (0.4, 0.5, 0.6, 0.7, 0.8)
BEHAVIOR_ANSWER = "answer"
BEHAVIOR_REFUSE = "refuse"
BEHAVIORS = (BEHAVIOR_ANSWER, BEHAVIOR_REFUSE)


@dataclass(frozen=True)
class EvalEntry:
    """
    One query from the evaluation file before IDs are resolved.
    """

    query: str
    expected_questions: tuple[str, ...]
    expected_ids: tuple[str, ...]
    category: str
    expected_behavior: str


@dataclass(frozen=True)
class ResolvedEntry:
    """
    One evaluation query with expected questions and IDs resolved.
    """

    query: str
    expected_questions: frozenset[str]
    expected_ids: frozenset[str]
    category: str
    expected_behavior: str


@dataclass(frozen=True)
class QueryOutcome:
    """
    Retrieval results for one evaluation query.
    """

    query: str
    category: str
    expected_behavior: str
    expected_questions: frozenset[str]
    first_hit_rank: int | None
    best_expected_distance: float | None
    distances: tuple[float, ...]
    retrieved: tuple[str, ...]


def load_entries(path: Path) -> list[EvalEntry]:
    """
    Read and validate the evaluation query file.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Format JSON berkas evaluasi tidak valid pada "
            f"baris {exc.lineno}, kolom {exc.colno}."
        ) from exc

    if not isinstance(raw, list):
        raise TypeError(f"{path} harus berisi daftar JSON")

    entries = []

    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TypeError(f"entri {index} harus berupa objek")

        query = item.get("query")
        expected_questions = item.get("expected_questions", [])
        expected_ids = item.get("expected_ids", [])
        category = item.get("category", "uncategorized")
        behavior = item.get("expected_behavior")

        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"entri {index} tidak memiliki query")

        if not isinstance(expected_questions, list) or not all(
            isinstance(question, str) and question.strip()
            for question in expected_questions
        ):
            raise ValueError(
                f"entri {index} memiliki expected_questions yang tidak valid"
            )

        if not isinstance(expected_ids, list) or not all(
            isinstance(qa_id, str) and qa_id.strip() for qa_id in expected_ids
        ):
            raise ValueError(
                f"entri {index} memiliki expected_ids yang tidak valid"
            )

        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"entri {index} memiliki kategori yang tidak valid")

        has_expectations = bool(expected_questions or expected_ids)

        if behavior is None:
            behavior = (
                BEHAVIOR_ANSWER if has_expectations else BEHAVIOR_REFUSE
            )

        if behavior not in BEHAVIORS:
            raise ValueError(
                f"entri {index} memiliki expected_behavior yang tidak valid"
            )

        if behavior == BEHAVIOR_REFUSE and has_expectations:
            raise ValueError(
                f"entri {index} berperilaku 'refuse' tetapi memiliki "
                "dokumen yang diharapkan"
            )

        if behavior == BEHAVIOR_ANSWER and not has_expectations:
            raise ValueError(
                f"entri {index} berperilaku 'answer' tetapi tidak memiliki "
                "dokumen yang diharapkan"
            )

        entries.append(
            EvalEntry(
                query=query.strip(),
                expected_questions=tuple(expected_questions),
                expected_ids=tuple(expected_ids),
                category=category.strip(),
                expected_behavior=behavior,
            )
        )

    if not entries:
        raise ValueError(f"{path} tidak memiliki entri")

    return entries


def resolve_entries(
    entries: list[EvalEntry],
    rows: list[tuple[str, str]],
) -> list[ResolvedEntry]:
    """
    Resolve expected question text and IDs against the loaded QA rows.
    """
    question_to_ids: dict[str, list[str]] = {}
    id_to_question: dict[str, str] = {}

    for index, (question, _) in enumerate(rows):
        qa_id = f"qa-{index}"
        question_to_ids.setdefault(question, []).append(qa_id)
        id_to_question[qa_id] = question

    resolved = []

    for entry in entries:
        expected_questions = set(entry.expected_questions)
        expected_ids = set(entry.expected_ids)

        unknown_ids = sorted(expected_ids - set(id_to_question))

        if unknown_ids:
            raise ValueError(
                f"query {entry.query!r} mereferensikan ID yang tidak "
                f"dikenal: {unknown_ids}"
            )

        for qa_id in expected_ids:
            expected_questions.add(id_to_question[qa_id])

        unknown_questions = sorted(
            expected_questions - set(question_to_ids)
        )

        if unknown_questions:
            raise ValueError(
                f"query {entry.query!r} mereferensikan pertanyaan yang "
                f"tidak dikenal: {unknown_questions}"
            )

        for question in expected_questions:
            expected_ids.update(question_to_ids[question])

        resolved.append(
            ResolvedEntry(
                query=entry.query,
                expected_questions=frozenset(expected_questions),
                expected_ids=frozenset(expected_ids),
                category=entry.category,
                expected_behavior=entry.expected_behavior,
            )
        )

    return resolved


def rank_first_hit(
    retrieved: tuple[str, ...],
    expected_questions: frozenset[str],
) -> int | None:
    """
    Return the 1-based rank of the first expected document, if any.
    """
    for rank, document in enumerate(retrieved, start=1):
        if document in expected_questions:
            return rank

    return None


def best_expected_distance(
    distances: tuple[float, ...],
    retrieved: tuple[str, ...],
    expected_questions: frozenset[str],
) -> float | None:
    """
    Return the closest distance among the expected documents.
    """
    matches = [
        distance
        for distance, document in zip(distances, retrieved)
        if document in expected_questions
    ]

    return min(matches) if matches else None


def evaluate_query(
    retriever: RetrieverService,
    entry: ResolvedEntry,
    top_k: int,
) -> QueryOutcome:
    """
    Retrieve top-k documents for one query and record the outcome.
    """
    results = retriever.search(
        entry.query,
        n_results=top_k,
        max_distance=MAX_RETRIEVAL_DISTANCE,
    )

    retrieved = tuple(result["document"] for result in results)
    distances = tuple(float(result["distance"]) for result in results)

    return QueryOutcome(
        query=entry.query,
        category=entry.category,
        expected_behavior=entry.expected_behavior,
        expected_questions=entry.expected_questions,
        first_hit_rank=rank_first_hit(
            retrieved,
            entry.expected_questions,
        ),
        best_expected_distance=best_expected_distance(
            distances,
            retrieved,
            entry.expected_questions,
        ),
        distances=distances,
        retrieved=retrieved,
    )


def summarize(
    outcomes: list[QueryOutcome],
    top_k: int,
) -> dict:
    """
    Compute overall recall@k, MRR, and distance statistics.
    """
    answerable = [
        outcome
        for outcome in outcomes
        if outcome.expected_behavior == BEHAVIOR_ANSWER
    ]
    off_topic = [
        outcome
        for outcome in outcomes
        if outcome.expected_behavior == BEHAVIOR_REFUSE
    ]

    recall = {
        k: (
            sum(
                outcome.first_hit_rank is not None
                and outcome.first_hit_rank <= k
                for outcome in answerable
            )
            / len(answerable)
            if answerable
            else 0.0
        )
        for k in range(1, top_k + 1)
    }

    reciprocal_ranks = [
        1.0 / outcome.first_hit_rank
        if outcome.first_hit_rank is not None
        else 0.0
        for outcome in answerable
    ]
    expected_distances = [
        outcome.best_expected_distance
        for outcome in answerable
        if outcome.best_expected_distance is not None
    ]

    return {
        "answerable": len(answerable),
        "off_topic": len(off_topic),
        "recall": recall,
        "mrr": (
            statistics.fmean(reciprocal_ranks)
            if reciprocal_ranks
            else 0.0
        ),
        "mean_expected_distance": (
            statistics.fmean(expected_distances)
            if expected_distances
            else None
        ),
        "median_expected_distance": (
            statistics.median(expected_distances)
            if expected_distances
            else None
        ),
        "misses": [
            outcome.query
            for outcome in answerable
            if outcome.first_hit_rank is None
        ],
    }


def threshold_table(
    outcomes: list[QueryOutcome],
    thresholds: tuple[float, ...],
) -> list[dict]:
    """
    Sweep distance cutoffs and report kept hits vs blocked off-topic queries.
    """
    answerable = [
        outcome
        for outcome in outcomes
        if outcome.expected_behavior == BEHAVIOR_ANSWER
    ]
    off_topic = [
        outcome
        for outcome in outcomes
        if outcome.expected_behavior == BEHAVIOR_REFUSE
    ]

    rows = []

    for threshold in thresholds:
        kept = sum(
            outcome.best_expected_distance is not None
            and outcome.best_expected_distance <= threshold
            for outcome in answerable
        )
        blocked = sum(
            not any(distance <= threshold for distance in outcome.distances)
            for outcome in off_topic
        )

        rows.append(
            {
                "threshold": threshold,
                "expected_kept": (
                    kept / len(answerable) if answerable else 0.0
                ),
                "off_topic_blocked": (
                    blocked / len(off_topic) if off_topic else 0.0
                ),
            }
        )

    return rows


def off_topic_details(
    outcomes: list[QueryOutcome],
    threshold: float,
) -> list[dict]:
    """
    Report whether the configured cutoff rejects each out-of-scope query.

    A rejected query never reaches the language model. A query that passes the
    cutoff is not necessarily answered: it still relies on the LLM unsure rule.
    """
    rows = []

    for outcome in outcomes:
        if outcome.expected_behavior != BEHAVIOR_REFUSE:
            continue

        # Equal distances keep the first-ranked result.
        nearest = min(
            zip(outcome.distances, outcome.retrieved),
            key=lambda pair: pair[0],
            default=None,
        )

        if nearest is None:
            nearest_distance = None
            nearest_document = None
            refused = True
        else:
            nearest_distance, nearest_document = nearest
            refused = nearest_distance > threshold

        rows.append(
            {
                "query": outcome.query,
                "nearest_distance": nearest_distance,
                "nearest_document": nearest_document,
                "refused": refused,
            }
        )

    return rows


def category_table(outcomes: list[QueryOutcome], top_k: int) -> list[dict]:
    """
    Break down recall@k and MRR by evaluation category.
    """
    groups: dict[str, list[QueryOutcome]] = {}

    for outcome in outcomes:
        groups.setdefault(outcome.category, []).append(outcome)

    rows = []

    for category, items in sorted(groups.items()):
        answerable = [
            outcome
            for outcome in items
            if outcome.expected_behavior == BEHAVIOR_ANSWER
        ]

        if answerable:
            recall = sum(
                outcome.first_hit_rank is not None
                and outcome.first_hit_rank <= top_k
                for outcome in answerable
            ) / len(answerable)
            mrr = statistics.fmean(
                1.0 / outcome.first_hit_rank
                if outcome.first_hit_rank is not None
                else 0.0
                for outcome in answerable
            )
        else:
            recall = None
            mrr = None

        rows.append(
            {
                "category": category,
                "queries": len(items),
                "answerable": len(answerable),
                "recall_at_k": recall,
                "mrr": mrr,
            }
        )

    return rows


def build_retriever(
    rows: list[tuple[str, str]],
    service_settings: Settings,
) -> tuple[RetrieverService, Path]:
    """
    Build a temporary collection for one embedding model.
    """
    temp_dir = Path(tempfile.mkdtemp(prefix="vectra-eval-"))

    succeeded = False
    try:
        retriever = RetrieverService(
            path=temp_dir,
            settings=service_settings,
        )
        retriever.add_documents(
            [question for question, _ in rows],
            [
                {
                    "question": question,
                    "answer": answer,
                    "source": "qa.csv",
                }
                for question, answer in rows
            ],
            [f"qa-{index}" for index in range(len(rows))],
        )

        succeeded = True
        return retriever, temp_dir
    finally:
        if not succeeded:
            shutil.rmtree(temp_dir, ignore_errors=True)


def print_report(
    model: str,
    report: dict,
    top_k: int,
    verbose: bool,
) -> None:
    """
    Print a human-readable report for one embedding model.
    """
    summary = report["summary"]
    blocks = [
        "\n".join(
            [
                f"Model embedding: {model}",
                (
                    f"Pertanyaan: {summary['answerable']} dapat dijawab, "
                    f"{summary['off_topic']} di luar cakupan"
                ),
                f"Top-k: {top_k}",
            ]
        ),
        format_ranking_metrics(summary),
        format_threshold_metrics(report["thresholds"]),
        format_category_metrics(report["categories"]),
        format_off_topic_metrics(
            report["off_topic_threshold"],
            report["off_topic_details"],
        ),
    ]

    if verbose and summary["misses"]:
        blocks.append(format_miss_details(report["miss_details"]))

    print("\n" + "\n\n".join(blocks))


def format_ranking_metrics(summary: dict) -> str:
    """
    Format MRR, recall, and expected-distance statistics.
    """
    lines = [
        "Metrik peringkat",
        f"  MRR: {summary['mrr']:.3f}",
    ]

    for k, value in summary["recall"].items():
        lines.append(f"  recall@{k}: {value:.3f}")

    if summary["mean_expected_distance"] is not None:
        lines.extend(
            [
                (
                    "  rata-rata jarak dokumen yang diharapkan: "
                    f"{summary['mean_expected_distance']:.3f}"
                ),
                (
                    "  median jarak dokumen yang diharapkan: "
                    f"{summary['median_expected_distance']:.3f}"
                ),
            ]
        )

    return "\n".join(lines)


def format_threshold_metrics(thresholds: list[dict]) -> str:
    """
    Format the distance-threshold sweep.
    """
    lines = [
        "Sapuan ambang jarak",
        "  ambang  harapan terjaga  luar cakupan tertolak",
    ]

    for row in thresholds:
        lines.append(
            f"  {row['threshold']:.2f}       "
            f"{row['expected_kept']:.3f}          "
            f"{row['off_topic_blocked']:.3f}"
        )

    return "\n".join(lines)


def format_category_metrics(categories: list[dict]) -> str:
    """
    Format the per-category recall and MRR breakdown.
    """
    lines = [
        "Per kategori",
        "  kategori                          jumlah  recall@k  MRR",
    ]

    for row in categories:
        recall = (
            f"{row['recall_at_k']:.3f}"
            if row["recall_at_k"] is not None
            else "-"
        )
        mrr = f"{row['mrr']:.3f}" if row["mrr"] is not None else "-"
        lines.append(
            f"  {row['category']:<32}  "
            f"{row['queries']:>7}  "
            f"{recall:>8}  {mrr:>4}"
        )

    return "\n".join(lines)


def format_off_topic_metrics(threshold: float, details: list[dict]) -> str:
    """
    Format the per-query off-topic gate results.
    """
    lines = [
        f"Perilaku pertanyaan di luar cakupan (ambang {threshold:.2f})"
    ]

    if not details:
        lines.append("  Tidak ada pertanyaan di luar cakupan.")
    else:
        lines.append("  status        jarak  pertanyaan")

        for row in details:
            distance = (
                f"{row['nearest_distance']:.3f}"
                if row["nearest_distance"] is not None
                else "-"
            )
            status = "ditolak" if row["refused"] else "lolos ke LLM"
            lines.append(f"  {status:<12}  {distance:>5}  {row['query']}")

        refused = sum(row["refused"] for row in details)
        lines.append(
            f"  {refused} dari {len(details)} pertanyaan di luar cakupan "
            "ditolak oleh ambang retrieval."
        )

    return "\n".join(lines)


def format_miss_details(misses: list[dict]) -> str:
    """
    Format retrieved documents for answerable queries that missed expectations.
    """
    lines = ["Pertanyaan tanpa dokumen yang diharapkan"]

    for miss in misses:
        lines.append(f"  - {miss['query']}")
        for document, distance in zip(
            miss["retrieved"],
            miss["distances"],
        ):
            lines.append(f"      {distance:.3f}  {document}")

    return "\n".join(lines)


def print_comparison(reports: dict[str, dict], top_k: int) -> None:
    """
    Print a compact model comparison table.
    """
    print("\nPerbandingan model")
    print("  model                                              R@k     MRR")

    for model, report in reports.items():
        summary = report["summary"]
        recall = summary["recall"][top_k]
        print(
            f"  {model:<50}  {recall:.3f}  {summary['mrr']:.3f}"
        )


def parse_thresholds(value: str) -> tuple[float, ...]:
    """
    Parse and validate comma-separated distance thresholds.
    """
    try:
        thresholds = sorted(
            {
                float(part.strip())
                for part in value.split(",")
                if part.strip()
            }
        )
    except ValueError as exc:
        raise ValueError(
            "ambang harus berupa angka yang dipisahkan koma"
        ) from exc

    if not thresholds:
        raise ValueError("setidaknya satu ambang diperlukan")

    if any(
        not math.isfinite(threshold)
        or threshold < 0.0
        or threshold > MAX_RETRIEVAL_DISTANCE
        for threshold in thresholds
    ):
        raise ValueError(
            "ambang harus berupa angka terbatas antara "
            f"0 dan {MAX_RETRIEVAL_DISTANCE:g}"
        )

    return tuple(thresholds)


def parse_models(value: str) -> list[str]:
    """
    Parse the model list, defaulting to the configured embedding model.
    """
    models = [
        model.strip()
        for model in value.split(",")
        if model.strip()
    ]

    return models or [settings.EMBEDDING_MODEL]


def run_model(
    model: str,
    rows: list[tuple[str, str]],
    entries: list[ResolvedEntry],
    top_k: int,
    thresholds: tuple[float, ...],
    verbose: bool,
) -> dict:
    """
    Evaluate one embedding model and return its report.
    """
    model_settings = replace(settings, EMBEDDING_MODEL=model)
    retriever, temp_dir = build_retriever(rows, model_settings)

    try:
        outcomes = [
            evaluate_query(retriever, entry, top_k)
            for entry in entries
        ]
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    off_topic_threshold = model_settings.RETRIEVAL_MAX_DISTANCE
    report = {
        "model": model,
        "top_k": top_k,
        "summary": summarize(outcomes, top_k),
        "thresholds": threshold_table(outcomes, thresholds),
        "categories": category_table(outcomes, top_k),
        "off_topic_threshold": off_topic_threshold,
        "off_topic_details": off_topic_details(
            outcomes,
            off_topic_threshold,
        ),
        "miss_details": [
            {
                "query": outcome.query,
                "retrieved": outcome.retrieved[:3],
                "distances": outcome.distances[:3],
            }
            for outcome in outcomes
            if outcome.expected_behavior == BEHAVIOR_ANSWER
            and outcome.first_hit_rank is None
        ],
    }

    print_report(model, report, top_k, verbose)

    return report


def main(argv: list[str] | None = None) -> int:
    """
    Parse arguments, run retrieval evaluation, and optionally write JSON.
    """
    parser = argparse.ArgumentParser(
        description="Evaluasi kualitas retrieval VECTRA.",
    )
    parser.add_argument(
        "--csv",
        default=str(DEFAULT_CSV),
        help="Berkas CSV dengan kolom 'question' dan 'answer'.",
    )
    parser.add_argument(
        "--queries",
        default=str(DEFAULT_QUERIES),
        help="Berkas JSON berisi kumpulan pertanyaan evaluasi.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Jumlah dokumen yang diambil per pertanyaan.",
    )
    parser.add_argument(
        "--models",
        default="",
        help=(
            "Model embedding yang dipisahkan koma. Default: EMBEDDING_MODEL "
            "yang dikonfigurasi."
        ),
    )
    parser.add_argument(
        "--thresholds",
        default=",".join(str(value) for value in DEFAULT_THRESHOLDS),
        help="Ambang jarak kosinus yang dipisahkan koma.",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Berkas tujuan laporan JSON (opsional).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Tampilkan pertanyaan tanpa dokumen yang diharapkan.",
    )
    args = parser.parse_args(argv)

    if args.top_k < 1:
        parser.error("--top-k harus lebih besar dari nol")

    csv_path = Path(args.csv)

    if not csv_path.exists():
        parser.error(f"Berkas CSV tidak ditemukan: {csv_path}")

    queries_path = Path(args.queries)

    if not queries_path.exists():
        parser.error(f"Berkas evaluasi tidak ditemukan: {queries_path}")

    try:
        thresholds = parse_thresholds(args.thresholds)
    except ValueError as exc:
        parser.error(str(exc))

    try:
        rows = read_qa_rows(csv_path)
    except CSVFormatError as exc:
        parser.error(str(exc))

    if not rows:
        parser.error(
            f"Tidak ada baris QA yang dapat digunakan di {csv_path}"
        )

    try:
        entries = resolve_entries(load_entries(queries_path), rows)
    except (TypeError, ValueError) as exc:
        parser.error(str(exc))

    reports = {}

    for model in parse_models(args.models):
        reports[model] = run_model(
            model,
            rows,
            entries,
            args.top_k,
            thresholds,
            args.verbose,
        )

    if len(reports) > 1:
        print_comparison(reports, args.top_k)

    if args.output:
        output_path = Path(args.output)
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                json.dumps(reports, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            parser.error(f"Gagal menulis laporan JSON ke: {output_path}")
        print(f"\nLaporan JSON ditulis ke {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
