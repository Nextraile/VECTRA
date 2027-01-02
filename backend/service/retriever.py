"""
Chroma-backed retrieval over embedded library documents.

This module initializes the persistent vector collection, batches document
upserts, resets the collection, and performs cosine-similarity searches.
"""

from pathlib import Path

import chromadb
from chromadb.errors import NotFoundError
from chromadb.utils.embedding_functions import (
    SentenceTransformerEmbeddingFunction,
)

from common.config import Settings
from common.config import settings as default_settings

COLLECTION_NAME = "vectra"

class RetrieverService:
    """
    Manage the sentence embeddings and persistent Chroma collection.
    """
    def __init__(
        self,
        path: Path | str | None = None,
        *,
        validate_embedding_model: bool = True,
        settings: Settings | None = None,
    ):
        """
        Initialize embeddings and open or create the configured collection.

        Set ``validate_embedding_model`` to False only for ingestion flows that
        rebuild the collection immediately, so a stale model can still be reset.
        """
        self.settings = settings or default_settings
        self.embedding_function = SentenceTransformerEmbeddingFunction(
            model_name=self.settings.EMBEDDING_MODEL
        )

        self.client = chromadb.PersistentClient(
            path=str(path or self.settings.CHROMA_PATH)
        )

        self.collection = self._get_collection(validate_embedding_model)

    def _get_collection(self, validate_embedding_model: bool = True):
        """
        Open or create the collection and reject mixed embedding-model vectors.
        """
        metadata = {
            "hnsw:space": "cosine",
            "embedding_model": self.settings.EMBEDDING_MODEL,
        }

        persisted_collection = None

        if validate_embedding_model:
            persisted_collection = self._get_persisted_collection()

            if persisted_collection is not None:
                self._check_persisted_embedding_model(persisted_collection)

        collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embedding_function,
            metadata=metadata,
        )

        if (
            validate_embedding_model
            and persisted_collection is not None
            and not (persisted_collection.metadata or {}).get("embedding_model")
        ):
            # Chroma stored the model in its own config; stamp our marker too.
            collection.modify(
                metadata={
                    **(persisted_collection.metadata or {}),
                    **metadata,
                }
            )

        return collection

    def _get_persisted_collection(self):
        """
        Read the stored collection without replacing its embedding config.

        Chroma reports the requested embedding function in ``configuration_json``
        when using ``get_or_create_collection``, so the persisted model must be
        read through a plain ``get_collection`` call first.
        """
        try:
            return self.client.get_collection(
                name=COLLECTION_NAME,
                embedding_function=None,
            )
        except (NotFoundError, ValueError):
            return None

    def _check_persisted_embedding_model(self, collection) -> None:
        """
        Refuse to use vectors embedded with a different or unknown model.
        """
        persisted_model = self._persisted_embedding_model(collection)

        if persisted_model and persisted_model != self.settings.EMBEDDING_MODEL:
            raise RuntimeError(
                "Model embedding untuk koleksi Chroma yang ada tidak cocok: "
                f"tersimpan={persisted_model!r}, "
                f"dikonfigurasi={self.settings.EMBEDDING_MODEL!r}. "
                "Bangun ulang koleksi dengan "
                "`python -m ingestion.load_qa --csv data/qa.csv --reset`."
            )

        if persisted_model is None and collection.count() > 0:
            raise RuntimeError(
                "Koleksi Chroma yang ada tidak memiliki metadata model "
                "embedding, sehingga vektornya tidak dapat dipercaya. "
                "Bangun ulang koleksi dengan "
                "`python -m ingestion.load_qa --csv data/qa.csv --reset`."
            )

    @staticmethod
    def _persisted_embedding_model(collection) -> str | None:
        """
        Read the model recorded in collection metadata or Chroma's config.
        """
        metadata_model = (collection.metadata or {}).get("embedding_model")

        if metadata_model:
            return metadata_model

        configuration = collection.configuration_json or {}
        embedding_config = configuration.get("embedding_function") or {}
        model_config = embedding_config.get("config") or {}

        return model_config.get("model_name")

    def reset(self) -> None:
        """
        Delete and recreate the named collection.
        """
        try:
            self.client.delete_collection(COLLECTION_NAME)
        except NotFoundError:
            # The collection may not exist yet; nothing to delete.
            pass

        self.collection = self._get_collection()

    def search(
        self,
        query: str,
        n_results: int | None = None,
        max_distance: float | None = None,
    ) -> list[dict]:
        """
        Query the collection and return documents within the distance cutoff.
        """
        if not query or not query.strip():
            return []

        count = self.collection.count()

        if count == 0:
            return []

        if n_results is None:
            n_results = self.settings.RETRIEVAL_TOP_K

        if max_distance is None:
            max_distance = self.settings.RETRIEVAL_MAX_DISTANCE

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
                distances,
                strict=True,
            )
            if distance is not None and distance <= max_distance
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
                "Jumlah documents, metadatas, dan IDs harus sama."
            )

        if batch_size < 1:
            raise ValueError("batch_size harus lebih besar dari nol.")

        for start in range(0, len(documents), batch_size):
            end = start + batch_size

            self.collection.upsert(
                ids=ids[start:end],
                documents=documents[start:end],
                metadatas=metadatas[start:end],
            )

    @staticmethod
    def _row(row_id: str, document: str | None, metadata: dict | None) -> dict:
        return {
            "id": str(row_id),
            "document": document or "",
            "metadata": metadata or {},
        }

    def list_documents(
        self,
        limit: int = 20,
        offset: int = 0,
        search: str | None = None,
        sort_by: str = "question",
        sort_order: str = "asc",
    ) -> tuple[list[dict], int]:
        """Return a filtered, sorted page of Chroma rows and the filtered count."""
        if sort_by not in (
            "question",
            "answers",
            "source",
            "id",
            "created_at",
            "updated_at",
        ):
            raise ValueError("sort_by tidak didukung.")
        if sort_order not in ("asc", "desc"):
            raise ValueError("sort_order harus 'asc' atau 'desc'.")

        result = self.collection.get(include=["documents", "metadatas"])
        ids = result.get("ids") or []
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []

        items = [
            self._row(row_id, document, metadata)
            for row_id, document, metadata in zip(
                ids, documents, metadatas, strict=True
            )
        ]

        needle = (search or "").strip().casefold()
        if needle:
            items = [
                item
                for item in items
                if needle in (item["document"] or "").casefold()
                or needle
                in str(
                    item["metadata"].get("answers")
                    or item["metadata"].get("answer")
                    or ""
                ).casefold()
            ]

        total = len(items)

        if sort_by == "id":
            key = lambda item: item["id"].casefold()
        elif sort_by == "answers":
            key = lambda item: str(
                item["metadata"].get("answers")
                or item["metadata"].get("answer")
                or ""
            ).casefold()
        elif sort_by == "source":
            key = lambda item: str(
                item["metadata"].get("source") or ""
            ).casefold()
        elif sort_by == "created_at":
            key = lambda item: str(item["metadata"].get("created_at") or "")
        elif sort_by == "updated_at":
            key = lambda item: str(item["metadata"].get("updated_at") or "")
        else:
            key = lambda item: str(
                item["metadata"].get("question") or item["document"] or ""
            ).casefold()

        items.sort(key=key, reverse=sort_order == "desc")
        return items[offset : offset + limit], total

    def get_document(self, document_id: str) -> dict | None:
        """Fetch one Chroma row by ID, or return None when missing."""
        result = self.collection.get(
            ids=[document_id],
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        if not ids:
            return None

        documents = result.get("documents") or [""]
        metadatas = result.get("metadatas") or [{}]
        return self._row(ids[0], documents[0], metadatas[0])

    def find_by_question(self, question: str) -> list[dict]:
        """Find rows whose metadata question exactly matches."""
        result = self.collection.get(
            where={"question": question},
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []
        return [
            self._row(row_id, document, metadata)
            for row_id, document, metadata in zip(
                ids, documents, metadatas, strict=True
            )
        ]

    def upsert_document(self, document_id: str, record) -> None:
        """Create (or replace) a Chroma row, embedding its question."""
        self.collection.upsert(
            ids=[document_id],
            documents=[record.question],
            metadatas=[record.to_chroma_metadata()],
        )

    def update_document(self, document_id: str, record) -> None:
        """Update an existing Chroma row in place."""
        self.collection.update(
            ids=[document_id],
            documents=[record.question],
            metadatas=[record.to_chroma_metadata()],
        )

    def delete_document(self, document_id: str) -> bool:
        """Delete a Chroma row; return False when it did not exist."""
        existing = self.collection.get(
            ids=[document_id],
            include=["documents"],
        )
        if not (existing.get("ids") or []):
            return False
        self.collection.delete(ids=[document_id])
        return True
