"""Measure retrieval: how often is the passage with the answer among the top k?

    python evaluation/run.py                    compare chunk sizes
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "true")

from django.conf import settings  # noqa: E402

from rag import index  # noqa: E402
from rag.chunking import chunk_pages  # noqa: E402

questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
pages = [(None, (HERE / "handbook.txt").read_text(encoding="utf-8"))]

with tempfile.TemporaryDirectory() as folder:
    settings.INDEX_DIR = Path(folder)
    print(f"{len(questions)} questions, model {settings.EMBED_MODEL}")
    print("chunk words / overlap   chunks   hit@1   hit@4   MRR@4")
    for size, overlap in [(200, 0), (120, 25), (60, 15), (40, 10)]:
        texts = [text for _, text in chunk_pages(pages, size, overlap)]
        index.build("eval", texts)
        ranks, missed = [], []
        for q in questions:
            found = [texts[p] for p, _ in index.search("eval", q["question"], top_k=4)]
            rank = next((n for n, t in enumerate(found, 1) if q["expect"] in t), None)
            ranks.append(rank)
            if rank is None:
                missed.append(q["question"])
        n = len(ranks)
        print(f"{size:>6} / {overlap:<14} {len(texts):>6} {sum(r == 1 for r in ranks):>5}/{n} "
              f"{sum(r is not None for r in ranks):>5}/{n} {sum(1 / r for r in ranks if r) / n:>7.2f}")
        for question in missed:
            print("       missed:", question)
