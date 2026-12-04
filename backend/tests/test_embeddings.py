"""Unit tests for backend.app.rag.embeddings."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.rag.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    MAX_BATCH_SIZE,
    TASK_TYPE_DOCUMENT,
    TASK_TYPE_QUERY,
    embed_documents,
    embed_query,
    embed_texts,
)


def _make_fake_vector(seed: float) -> list[float]:
    return [seed] * EMBEDDING_DIMENSIONS


def test_embed_documents_batches_max_100_and_task_type() -> None:
    calls: list[dict] = []

    class FakeModels:
        def embed_content(self, *, model, contents, config):
            calls.append({"model": model, "contents": list(contents), "config": config})
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=_make_fake_vector(float(i))) for i in range(len(contents))]
            )

    fake_client = SimpleNamespace(models=FakeModels())
    texts = [f"Chunk {i}" for i in range(250)]

    vectors = embed_documents(texts, client=fake_client)

    assert len(vectors) == 250
    assert all(len(v) == EMBEDDING_DIMENSIONS for v in vectors)
    assert [len(c["contents"]) for c in calls] == [100, 100, 50]
    for call in calls:
        assert call["model"] == EMBEDDING_MODEL
        assert call["config"].task_type == TASK_TYPE_DOCUMENT
        assert call["config"].output_dimensionality == EMBEDDING_DIMENSIONS


def test_embed_query_uses_retrieval_query_task_type() -> None:
    captured: dict = {}

    class FakeModels:
        def embed_content(self, *, model, contents, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            return SimpleNamespace(embeddings=[SimpleNamespace(values=_make_fake_vector(0.5))])

    fake_client = SimpleNamespace(models=FakeModels())
    vector = embed_query("What is the minimum attendance percentage?", client=fake_client)

    assert len(vector) == EMBEDDING_DIMENSIONS
    assert captured["model"] == EMBEDDING_MODEL
    assert captured["contents"] == ["What is the minimum attendance percentage?"]
    assert captured["config"].task_type == TASK_TYPE_QUERY
    assert captured["config"].output_dimensionality == EMBEDDING_DIMENSIONS


def test_embed_texts_exponential_backoff_retries_and_recovers() -> None:
    attempts = 0
    sleep_delays: list[float] = []

    class FlakyModels:
        def embed_content(self, *, model, contents, config):
            nonlocal attempts
            attempts += 1
            if attempts <= 3:
                raise RuntimeError("429 Rate limit exceeded")
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=_make_fake_vector(1.0)) for _ in contents]
            )

    fake_client = SimpleNamespace(models=FlakyModels())
    vectors = embed_texts(
        ["hello"],
        client=fake_client,
        max_retries=4,
        base_delay=1.0,
        sleep_fn=sleep_delays.append,
    )

    assert attempts == 4
    assert sleep_delays == [1.0, 2.0, 4.0]
    assert len(vectors) == 1
    assert len(vectors[0]) == EMBEDDING_DIMENSIONS


def test_embed_texts_raises_after_exhausting_retries() -> None:
    sleep_delays: list[float] = []

    class FailingModels:
        def embed_content(self, *, model, contents, config):
            raise RuntimeError("Service unavailable")

    fake_client = SimpleNamespace(models=FailingModels())
    with pytest.raises(RuntimeError, match="Service unavailable"):
        embed_texts(
            ["hello"],
            client=fake_client,
            max_retries=2,
            base_delay=0.5,
            sleep_fn=sleep_delays.append,
        )

    assert sleep_delays == [0.5, 1.0]


def test_embed_texts_validation_guards() -> None:
    assert embed_texts([]) == []
    with pytest.raises(ValueError):
        embed_texts(["hello"], batch_size=MAX_BATCH_SIZE + 1)
    with pytest.raises(ValueError):
        embed_query("   ")
