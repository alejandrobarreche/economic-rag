"""Ayudas de redacción en español para textos generados sin LLM: artículos, nombres del
catálogo dentro de una frase y contracciones."""

from __future__ import annotations

import re

FEMININE_ENDINGS = ("a", "ión", "dad", "tud", "umbre", "sis")
PLURAL_FEMININE_ENDINGS = ("as", "ones", "des", "ces")
LEADING_ADJECTIVES = {"gran", "primera", "segunda", "nueva", "nuevo"}


def article(name: str, override: str | None = None) -> str:
    """Artículo de un nombre del catálogo por una regla simple (``override`` manda)."""
    if override is not None:
        return override
    words = name.split()
    first = words[0].lower()
    if first in LEADING_ADJECTIVES and len(words) > 1:
        first = words[1].lower()
    nxt = words[1].lower() if len(words) > 1 else ""
    if first.endswith("sis"):
        return "las" if nxt.endswith(("as", "es")) and not nxt.endswith("del") else "la"
    if first.endswith(PLURAL_FEMININE_ENDINGS):
        return "las"
    if first.endswith("s"):
        return "los"
    return "la" if first.endswith(FEMININE_ENDINGS) else "el"


def phrase(name: str, override: str | None = None, *, common: bool = False) -> str:
    """«la crisis del petróleo», «la Gran Depresión», «Bretton Woods»…

    El primer término va en minúscula si no es una sigla y le sigue una minúscula (o si
    ``common``, para nombres comunes como los indicadores). Con ``override`` (artículo fijado
    en el catálogo) el nombre se trata como propio y se deja tal cual.
    """
    name = re.sub(r"\s*\([^)]*\)", "", name).strip()
    words = name.split()
    first = words[0]
    follows_lower = len(words) > 1 and words[1][:1].islower()
    if override is None and (common or follows_lower) and not first.isupper():
        words[0] = first[0].lower() + first[1:]
    art = article(name, override)
    return f"{art} {' '.join(words)}".strip()


def contract(text: str) -> str:
    """Contracciones «a el» → «al» y «de el» → «del»."""
    return re.sub(r"\b(a|de) el\b", lambda m: "al" if m.group(1) == "a" else "del", text)
