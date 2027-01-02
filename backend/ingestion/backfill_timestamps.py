"""Backfill created_at/updated_at metadata for existing Chroma Q&A rows.

Safe to run repeatedly; only rows missing timestamps are updated.
"""

from service.qa_schema import utc_now_iso
from service.retriever import RetrieverService


def backfill_timestamps(retriever: RetrieverService) -> int:
    collection = retriever.collection
    result = collection.get(include=["metadatas"])
    ids = result.get("ids") or []
    metadatas = result.get("metadatas") or []
    if not ids:
        return 0

    now = utc_now_iso()
    changed_ids: list[str] = []
    changed_metadatas: list[dict] = []

    for row_id, metadata in zip(ids, metadatas, strict=True):
        meta = dict(metadata or {})
        created_at = meta.get("created_at")
        updated_at = meta.get("updated_at")
        if created_at and updated_at:
            continue

        created_at = created_at or updated_at or now
        updated_at = updated_at or created_at
        meta["created_at"] = created_at
        meta["updated_at"] = updated_at
        changed_ids.append(row_id)
        changed_metadatas.append(meta)

    if not changed_ids:
        return 0

    collection.update(ids=changed_ids, metadatas=changed_metadatas)
    return len(changed_ids)


def main() -> int:
    retriever = RetrieverService()
    count = backfill_timestamps(retriever)
    print(f"Backfilled timestamps for {count} Chroma rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
