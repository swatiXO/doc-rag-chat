"""One FAISS index per document. Vectors are normalised, so inner product is cosine similarity."""
import threading
from functools import lru_cache

import faiss
import numpy as np
from django.conf import settings

_lock = threading.Lock()


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.EMBED_MODEL)


def embed(texts):
    with _lock:
        vectors = _model().encode(list(texts), normalize_embeddings=True)
    return np.asarray(vectors, dtype="float32")


def _path(key):
    return settings.INDEX_DIR / f"{key}.faiss"


def build(key, texts):
    vectors = embed(texts)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    settings.INDEX_DIR.mkdir(exist_ok=True)
    # FAISS's own format, not pickle: loading a pickle can run code
    _path(key).write_bytes(faiss.serialize_index(index).tobytes())


def search(key, query, top_k=4):
    """[(position, score)], best first."""
    index = faiss.deserialize_index(np.frombuffer(_path(key).read_bytes(), dtype="uint8"))
    scores, positions = index.search(embed([query]), min(top_k, index.ntotal))
    return [(int(p), float(s)) for p, s in zip(positions[0], scores[0]) if p >= 0]


def delete(key):
    _path(key).unlink(missing_ok=True)
