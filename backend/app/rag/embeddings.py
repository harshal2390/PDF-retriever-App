"""The embedding model: turns text into a vector of 768 numbers that captures its meaning
(D-022). Similar meanings give vectors that point the same way, which is what vector
search compares (cosine distance in pgvector).

BAAI/bge-base-en-v1.5 runs locally on the CPU: free, private, no API limits. It was
trained for retrieval (question → passage) and measured ~140 ms per chunk on our CPU,
10x faster than Qwen3-Embedding-0.6B. It is loaded once (at startup, see main.py).

Chunks and questions are embedded differently on purpose: bge expects a short
instruction in front of a search question and plain text for passages. Questions are
embedded in Slice 3 (retriever.py).
"""

from functools import cache

from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL_NAME = "BAAI/bge-base-en-v1.5"


@cache
def get_embedding_model() -> SentenceTransformer:
    # First call downloads the model (~440 MB) into the Hugging Face cache.
    return SentenceTransformer(EMBEDDING_MODEL_NAME, device="cpu")


def embed_documents(texts: list[str]) -> list[list[float]]:
    """Vectors for document chunks. CPU-heavy: call it from a thread, never directly in async code.

    normalize_embeddings: every vector gets length 1, so cosine distance only compares direction.
    """
    vectors = get_embedding_model().encode(texts, batch_size=16, normalize_embeddings=True)
    return vectors.tolist()
