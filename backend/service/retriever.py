"""
Chroma-backed retrieval over embedded library documents.

This module initializes the persistent vector collection, batches document
upserts, resets the collection, and performs cosine-similarity searches.
"""

from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import (
    SentenceTransformerEmbeddingFunction,
)

from common.config import settings

COLLECTION_NAME = "vectra"

class RetrieverService:
    """
    Manage the sentence embeddings and persistent Chroma collection.
    """
    def __init__(self, path: Path | str | None = None):
        """
        Initialize embeddings and open or create the configured collection.
        """
        self.embedding_function = SentenceTransformerEmbeddingFunction(
            model_name=settings.EMBEDDING_MODEL
        )

        self.client = chromadb.PersistentClient(
            path=str(path or settings.CHROMA_PATH)
        )

        self.collection = self._get_collection()

    def _get_collection(self):
        """
        Open or create the collection using cosine distance and configured embeddings.
        """
        return self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

    def reset(self) -> None:
        """
        Delete and recreate the named collection.
        """
        try:
            self.client.delete_collection(COLLECTION_NAME)
        except Exception:  # noqa: BLE001, S110
            # The collection may not exist yet; nothing to delete.
            pass

        self.collection = self._get_collection()

    def search(self, query: str, n_results: int | None = None) -> list[dict]:
        """
        Query the collection and return documents, metadata, and similarity distances.
        """
        if not query or not query.strip():
            return []

        count = self.collection.count()

        if count == 0:
            return []

        if n_results is None:
            n_results = settings.RETRIEVAL_TOP_K

        results = self.collection.query(
            query_texts=[query],
            n_results=min(n_results, count),
            include=["documents", "metadatas", "distances"],
        )

        documents = results["documents"][0] or []
        metadatas = results["metadatas"][0] or []
        distances = results["distances"][0] or []

        return [
            {
                "document": document,
                "metadata": metadata or {},
                "distance": distance,
            }
            for document, metadata, distance in zip(
                documents,
                metadatas,
                distances
            )
        ]

    def add_documents(
        self,
        documents: list[str],
        metadatas: list[dict],
        ids: list[str],
        batch_size: int = 256,
    ) -> None:
        """
        Upsert documents and metadata in bounded batches with ID validation.
        """
        if not documents:
            return

        if not (len(documents) == len(metadatas) == len(ids)):
            raise ValueError(
                "Documents, metadatas, and IDs must have equal lengths"
            )

        if batch_size < 1:
            raise ValueError("batch_size must be greater than zero")

        for start in range(0, len(documents), batch_size):
            end = start + batch_size

            self.collection.upsert(
                ids=ids[start:end],
                documents=documents[start:end],
                metadatas=metadatas[start:end],
            )
