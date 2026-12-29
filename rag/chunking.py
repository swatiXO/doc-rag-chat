"""Overlapping chunks that end on sentences where possible and remember their page.

The default embedding model reads at most 128 tokens, so longer chunks would be cut without warning.
"""
import re

# Latin sentence ends, plus the Urdu full stop and Arabic question mark
_SENTENCE_END = re.compile(r"(?<=[.!?\u06D4\u061F])\s+|\n+")


def chunk_pages(pages, max_words=60, overlap_words=15):
    if not 0 <= overlap_words < max_words:
        raise ValueError("overlap_words must be smaller than max_words")
    chunks = []
    for page, text in pages:
        current = []
        for sentence in _SENTENCE_END.split(text):
            words = sentence.split()
            while words:
                room = max_words - len(current)
                if len(words) > room and len(current) > overlap_words:
                    chunks.append((page, " ".join(current)))
                    current = current[len(current) - overlap_words:]
                    continue
                current += words[:room]
                words = words[room:]
        if current:
            chunks.append((page, " ".join(current)))
    return chunks
