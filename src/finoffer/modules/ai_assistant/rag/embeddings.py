"""Deterministic mock embedder (ADR-014: real embedding model deferred to its own ADR)."""

import hashlib
import math
import re

DIMENSIONS = 256
_TOKEN = re.compile(r"\w+", re.UNICODE)


class MockEmbedder:
    """Hashing bag-of-words. Same text always gives the same unit vector; no network call."""

    dimensions = DIMENSIONS

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * DIMENSIONS
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % DIMENSIONS
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[index] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))
