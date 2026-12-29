import hashlib
import re

import numpy as np
import pytest

from rag import index


def fake_embed(texts):
    """Bag-of-words vectors: texts that share words are similar. Fast, offline and repeatable."""
    out = np.zeros((len(texts), 256), dtype="float32")
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


@pytest.fixture(autouse=True)
def offline(monkeypatch, settings, tmp_path):
    settings.INDEX_DIR = tmp_path / "indexes"
    monkeypatch.setattr(index, "embed", fake_embed)
