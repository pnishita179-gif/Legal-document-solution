"""Embeddings: watsonx.ai when configured, otherwise a labelled local feature-hashing embedding."""
from __future__ import annotations

import hashlib
import logging
import math
import re

from app.ai.watsonx_client import WatsonxError, watsonx
from app.core.config import settings

log = logging.getLogger(__name__)
LOCAL_DIM = 384
LOCAL_MODEL = "local-feature-hash-384 (demo)"
_STOP = set("the a an of to and or in on for by with shall be is are this that any all such as at from its it which".split())


def _tokens(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def local_embed(text: str) -> list[float]:
    vec = [0.0] * LOCAL_DIM
    for tok in _tokens(text):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % LOCAL_DIM] += 1.0 if (h >> 9) & 1 else -1.0
    n = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / n for v in vec]


def embedding_model_name() -> str:
    return settings.WATSONX_EMBEDDING_MODEL_ID if settings.watsonx_configured else LOCAL_MODEL


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str]:
    if settings.watsonx_configured:
        try:
            return watsonx.embed(texts), settings.WATSONX_EMBEDDING_MODEL_ID
        except WatsonxError as exc:
            log.warning("watsonx embedding failed, using local embedding: %s", exc)
    return [local_embed(t) for t in texts], LOCAL_MODEL


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)
