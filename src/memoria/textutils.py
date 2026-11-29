"""Utilidades de texto compartidas: normalización, tokenización e idioma."""

from __future__ import annotations

import hashlib
import re

from bm25s.stopwords import STOPWORDS_SPANISH

from memoria.contracts.catalog import normalize_text

TOKEN_RE = re.compile(r"\w\w+", re.UNICODE)

# Stopwords en español de bm25s, normalizadas igual que el texto (sin tildes).
SPANISH_STOPWORDS: frozenset[str] = frozenset(normalize_text(w) for w in STOPWORDS_SPANISH)

_ENGLISH_HINTS = frozenset(
    "the of and to in is that for with as was were by on are this from which".split()
)


def tokenize(text: str, *, remove_stopwords: bool = True) -> list[str]:
    """Tokens en minúsculas y sin tildes, sin stopwords en español."""
    tokens = TOKEN_RE.findall(normalize_text(text))
    if remove_stopwords:
        tokens = [t for t in tokens if t not in SPANISH_STOPWORDS]
    return tokens


def detect_language(text: str) -> str:
    """Idioma aproximado (``es`` o ``en``) por frecuencia de palabras vacías."""
    words = TOKEN_RE.findall(normalize_text(text[:5000]))
    spanish = sum(1 for w in words if w in SPANISH_STOPWORDS)
    english = sum(1 for w in words if w in _ENGLISH_HINTS)
    return "en" if english > spanish else "es"


def short_hash(text: str, length: int = 10) -> str:
    """Hash sha256 corto de un texto."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def file_sha256(path) -> str:
    """Huella sha256 de un archivo."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
