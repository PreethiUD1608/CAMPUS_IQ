"""Gemini embedding helpers with batching (max 100), task types, and exponential backoff."""

from __future__ import annotations

import os
import time
from typing import Callable, Optional

from google import genai
from google.genai import types

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-004")
EMBEDDING_DIMENSIONS = 768
MAX_BATCH_SIZE = 100
TASK_TYPE_DOCUMENT = "RETRIEVAL_DOCUMENT"
TASK_TYPE_QUERY = "RETRIEVAL_QUERY"


def _get_client(client: Optional[genai.Client] = None) -> genai.Client:
    return client if client is not None else genai.Client()


def _extract_vectors(response: object, expected_count: int) -> list[list[float]]:
    embeddings = getattr(response, "embeddings", None)
    if embeddings is None:
        raise RuntimeError("Embedding response did not include 'embeddings'.")

    vectors = [list(item.values) for item in embeddings]
    if len(vectors) != expected_count:
        raise RuntimeError(
            f"Expected {expected_count} embedding vectors, received {len(vectors)}."
        )
    return vectors


def _embed_batch_with_retry(
    client: genai.Client,
    batch: list[str],
    *,
    task_type: str,
    model: str,
    dimensions: int,
    max_retries: int,
    base_delay: float,
    sleep_fn: Callable[[float], None],
) -> list[list[float]]:
    config = types.EmbedContentConfig(
        task_type=task_type,
        output_dimensionality=dimensions,
    )

    last_error: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            response = client.models.embed_content(
                model=model,
                contents=batch,
                config=config,
            )
            return _extract_vectors(response, expected_count=len(batch))
        except (ValueError, TypeError):
            raise
        except Exception as exc:  # noqa: BLE001 - retry transient SDK/network/rate-limit errors
            last_error = exc
            if attempt >= max_retries:
                break
            delay = base_delay * (2**attempt)
            sleep_fn(delay)

    assert last_error is not None
    raise last_error


def embed_texts(
    texts: list[str],
    *,
    task_type: str = TASK_TYPE_DOCUMENT,
    batch_size: int = MAX_BATCH_SIZE,
    model: str = EMBEDDING_MODEL,
    dimensions: int = EMBEDDING_DIMENSIONS,
    client: Optional[genai.Client] = None,
    max_retries: int = 5,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[list[float]]:
    """Embed texts using google-genai in batches of at most 100 with exponential backoff."""
    if not 1 <= batch_size <= MAX_BATCH_SIZE:
        raise ValueError(f"batch_size must be between 1 and {MAX_BATCH_SIZE}.")
    if dimensions <= 0:
        raise ValueError("dimensions must be positive.")
    if not texts:
        return []

    active_client = _get_client(client)
    vectors: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        batch_vectors = _embed_batch_with_retry(
            active_client,
            batch,
            task_type=task_type,
            model=model,
            dimensions=dimensions,
            max_retries=max_retries,
            base_delay=base_delay,
            sleep_fn=sleep_fn,
        )
        vectors.extend(batch_vectors)

    return vectors


def embed_documents(
    chunks: list[str],
    *,
    batch_size: int = MAX_BATCH_SIZE,
    model: str = EMBEDDING_MODEL,
    dimensions: int = EMBEDDING_DIMENSIONS,
    client: Optional[genai.Client] = None,
    max_retries: int = 5,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[list[float]]:
    """Embed document chunks using RETRIEVAL_DOCUMENT task type."""
    return embed_texts(
        chunks,
        task_type=TASK_TYPE_DOCUMENT,
        batch_size=batch_size,
        model=model,
        dimensions=dimensions,
        client=client,
        max_retries=max_retries,
        base_delay=base_delay,
        sleep_fn=sleep_fn,
    )


def embed_query(
    question: str,
    *,
    model: str = EMBEDDING_MODEL,
    dimensions: int = EMBEDDING_DIMENSIONS,
    client: Optional[genai.Client] = None,
    max_retries: int = 5,
    base_delay: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[float]:
    """Embed a search query using RETRIEVAL_QUERY task type."""
    if not question or not question.strip():
        raise ValueError("question cannot be empty")

    vectors = embed_texts(
        [question],
        task_type=TASK_TYPE_QUERY,
        batch_size=1,
        model=model,
        dimensions=dimensions,
        client=client,
        max_retries=max_retries,
        base_delay=base_delay,
        sleep_fn=sleep_fn,
    )
    return vectors[0]
