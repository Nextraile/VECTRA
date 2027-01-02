"""Migrate legacy Chroma Q&A row IDs (qa-0, qa-1, ...) to UUIDs.

Preserves documents, metadata, and existing embeddings; safe to run repeatedly.
"""

import uuid

from service.retriever import RetrieverService


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def migrate_ids(retriever: RetrieverService) -> int:
    """Replace non-UUID Chroma IDs with fresh UUIDs, preserving vectors."""
    collection = retriever.collection
    result = collection.get(
        include=["documents", "metadatas", "embeddings"],
    )
    ids = result.get("ids") or []
    if not ids:
        return 0

    old_ids: list[str] = []
    new_ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict] = []
    embeddings: list[list[float]] = []

    result_documents = result.get("documents") or []
    result_metadatas = result.get("metadatas") or []
    result_embeddings = result.get("embeddings")
    if result_embeddings is None:
        result_embeddings = []

    for index, old_id in enumerate(ids):
        if _is_uuid(old_id):
            continue

        old_ids.append(old_id)
        new_ids.append(str(uuid.uuid4()))
        documents.append(result_documents[index])
        metadatas.append(result_metadatas[index] or {})
        embedding = result_embeddings[index]
        if hasattr(embedding, "tolist"):
            embedding = embedding.tolist()
        embeddings.append(list(embedding))

    if not old_ids:
        return 0

    collection.add(
        ids=new_ids,
        documents=documents,
        metadatas=metadatas,
        embeddings=embeddings,
    )
    collection.delete(ids=old_ids)
    return len(old_ids)


def main() -> int:
    retriever = RetrieverService()
    count = migrate_ids(retriever)
    print(f"Migrated {count} Chroma rows to UUID IDs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
