"""The embedding model: turns text into a vector of 768 numbers that captures its meaning
(D-022). Similar meanings give vectors that point the same way, which is what vector
search compares (cosine distance in pgvector).

BAAI/bge-base-en-v1.5 runs locally: free, private, no API limits. It was trained for
retrieval (question → passage). It runs on the GPU when there is one (64 ms per chunk on
our GTX 1650), otherwise on the CPU (~140-170 ms), which is 10x faster than
Qwen3-Embedding-0.6B was (D-022, D-023). It is loaded once (at startup, see main.py).

Chunks and questions are embedded differently on purpose: bge expects a short
instruction in front of a search question and plain text for passages.
"""

from functools import cache

from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL_NAME = "BAAI/bge-base-en-v1.5"
# bge's own instruction for search questions (from the model card). Passages get no instruction.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@cache
def get_embedding_model() -> SentenceTransformer:
    # First call downloads the model (~440 MB) into the Hugging Face cache.
    # No device given: sentence-transformers uses the GPU (CUDA, or MPS on a Mac) when torch
    # can see one, otherwise the CPU. The laptop gets the GPU; the server the CPU (D-023).
    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Vectors for document chunks. CPU-heavy: call it from a thread, never directly in async code.

    normalize_embeddings: every vector gets length 1, so cosine distance only compares direction.
    """
    vectors = get_embedding_model().encode(texts, batch_size=16, normalize_embeddings=True)
    return vectors.tolist()


def embed_question(question: str) -> list[float]:
    """The vector of a search question (blocking, like embed_documents: call it from a thread)."""
    vector = get_embedding_model().encode(QUERY_INSTRUCTION + question, normalize_embeddings=True)
    return vector.tolist()
