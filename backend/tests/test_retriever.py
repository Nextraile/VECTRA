"""
Tests for Chroma collection creation, search, reset, batching, and validation.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from common.config import settings
from service.retriever import RetrieverService


def _mock_collection(
    count: int = 0,
    metadata: dict | None = None,
    configuration: dict | None = None,
) -> MagicMock:
    """
    Create a Chroma collection mock with a matching embedding-model marker.
    """
    collection = MagicMock()
    collection.count.return_value = count
    collection.metadata = (
        metadata
        if metadata is not None
        else {
            "hnsw:space": "cosine",
            "embedding_model": settings.EMBEDDING_MODEL,
        }
    )
    collection.configuration_json = configuration or {}

    return collection


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_search_returns_documents(
    mock_embedding,
    mock_client,
):
    """
    Map Chroma query results into document dictionaries.
    """
    collection = _mock_collection()
    collection.count.return_value = 2
    collection.query.return_value = {
        "documents": [["Document A", "Document B"]],
        "metadatas": [[{"source": "a"}, {"source": "b"}]],
        "distances": [[0.1, 0.2]],
    }

    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()
    results = service.search("library hours")

    assert len(results) == 2
    assert results[0]["document"] == "Document A"
    assert results[1]["distance"] == 0.2


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_search_returns_empty_when_collection_is_empty(
    mock_embedding,
    mock_client,
):
    """
    Avoid querying an empty collection.
    """
    collection = _mock_collection()
    collection.count.return_value = 0

    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()
    results = service.search("library hours")

    assert results == []
    collection.query.assert_not_called()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_search_returns_empty_for_blank_query(
    mock_embedding,
    mock_client,
):
    """
    Reject whitespace-only search queries without a backend call.
    """
    collection = _mock_collection()
    collection.count.return_value = 5

    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    assert service.search("   ") == []
    collection.query.assert_not_called()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_add_documents_upserts_in_batches(
    mock_embedding,
    mock_client,
):
    """
    Split document upserts across bounded batches.
    """
    collection = _mock_collection()
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()
    service.add_documents(
        ["d1", "d2", "d3"],
        [{}, {}, {}],
        ["1", "2", "3"],
        batch_size=2,
    )

    assert collection.upsert.call_count == 2
    assert collection.upsert.call_args_list[0].kwargs["ids"] == ["1", "2"]
    assert collection.upsert.call_args_list[1].kwargs["ids"] == ["3"]


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_reset_recreates_collection(
    mock_embedding,
    mock_client,
):
    """
    Delete and immediately recreate the named collection.
    """
    collection = _mock_collection()
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()
    service.reset()

    mock_client.return_value.delete_collection.assert_called_once_with("vectra")
    assert mock_client.return_value.get_or_create_collection.call_count == 2


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_add_documents_rejects_mismatched_lengths(
    mock_embedding,
    mock_client,
):
    """
    Reject documents, metadata, and IDs with mismatched lengths.
    """
    collection = _mock_collection()
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    with pytest.raises(ValueError, match="harus sama"):
        service.add_documents(
            ["d1"],
            [],
            ["1"],
        )


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_constructor_accepts_custom_path(
    mock_embedding,
    mock_client,
    tmp_path: Path,
):
    """
    Forward a caller-provided persistent database path to Chroma.
    """
    collection = _mock_collection()
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    RetrieverService(path=tmp_path)

    mock_client.assert_called_once_with(path=str(tmp_path))


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_search_filters_results_beyond_max_distance(
    mock_embedding,
    mock_client,
):
    """
    Drop retrieved documents whose cosine distance exceeds the cutoff.
    """
    collection = _mock_collection()
    collection.count.return_value = 3
    collection.query.return_value = {
        "documents": [["Document A", "Document B", "Document C"]],
        "metadatas": [[{"source": "a"}, {"source": "b"}, {"source": "c"}]],
        "distances": [[0.1, 0.5, 0.9]],
    }

    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()
    results = service.search("library hours", max_distance=0.5)

    assert [result["document"] for result in results] == [
        "Document A",
        "Document B",
    ]


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_search_returns_empty_when_all_results_exceed_max_distance(
    mock_embedding,
    mock_client,
):
    """
    Treat an all-weak result set as no match so the caller can answer unsure.
    """
    collection = _mock_collection()
    collection.count.return_value = 2
    collection.query.return_value = {
        "documents": [["Document A", "Document B"]],
        "metadatas": [[{"source": "a"}, {"source": "b"}]],
        "distances": [[0.8, 0.9]],
    }

    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    assert service.search("off topic", max_distance=0.6) == []


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_accepts_matching_embedding_model(
    mock_embedding,
    mock_client,
):
    """
    Use a collection whose recorded embedding model matches the setting.
    """
    collection = _mock_collection(count=2)
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    assert service.collection is collection
    collection.modify.assert_not_called()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_rejects_changed_embedding_model(
    mock_embedding,
    mock_client,
):
    """
    Refuse to query vectors embedded with a different model.
    """
    collection = _mock_collection(
        count=2,
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": "old-model",
        },
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    with pytest.raises(RuntimeError, match="tidak cocok"):
        RetrieverService()

    collection.modify.assert_not_called()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_ingestion_can_skip_embedding_model_validation(
    mock_embedding,
    mock_client,
):
    """
    Allow ingestion to open a stale collection so --reset can rebuild it.
    """
    collection = _mock_collection(
        count=2,
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": "old-model",
        },
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService(validate_embedding_model=False)

    assert service.collection is collection
    collection.modify.assert_not_called()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_rejects_unversioned_nonempty_collection(
    mock_embedding,
    mock_client,
):
    """
    Refuse a non-empty collection with no recorded embedding model.
    """
    collection = _mock_collection(
        count=2,
        metadata={"hnsw:space": "cosine"},
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    with pytest.raises(RuntimeError, match="tidak memiliki metadata model"):
        RetrieverService()


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_stamps_marker_on_empty_collection(
    mock_embedding,
    mock_client,
):
    """
    Record the embedding model when the existing collection is empty.
    """
    collection = _mock_collection(
        count=0,
        metadata={"hnsw:space": "cosine"},
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    assert service.collection is collection
    collection.modify.assert_called_once_with(
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": settings.EMBEDDING_MODEL,
        }
    )


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_accepts_matching_chroma_config(
    mock_embedding,
    mock_client,
):
    """
    Trust Chroma's persisted model config and stamp the local marker.
    """
    collection = _mock_collection(
        count=2,
        metadata={"hnsw:space": "cosine"},
        configuration={
            "embedding_function": {
                "type": "known",
                "name": "sentence_transformer",
                "config": {
                    "model_name": settings.EMBEDDING_MODEL,
                },
            }
        },
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    service = RetrieverService()

    assert service.collection is collection
    collection.modify.assert_called_once_with(
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": settings.EMBEDDING_MODEL,
        }
    )


@patch("service.retriever.chromadb.PersistentClient")
@patch("service.retriever.SentenceTransformerEmbeddingFunction")
def test_get_collection_rejects_changed_chroma_config(
    mock_embedding,
    mock_client,
):
    """
    Detect a model swap recorded only in Chroma's persisted config.
    """
    collection = _mock_collection(
        count=2,
        metadata={"hnsw:space": "cosine"},
        configuration={
            "embedding_function": {
                "type": "known",
                "name": "sentence_transformer",
                "config": {
                    "model_name": "old-model",
                },
            }
        },
    )
    mock_client.return_value.get_collection.return_value = collection
    mock_client.return_value.get_or_create_collection.return_value = collection

    with pytest.raises(RuntimeError, match="tidak cocok"):
        RetrieverService()

    collection.modify.assert_not_called()
