"""Países del catálogo generados desde una fuente de referencia, sin listas fijas.

``config/territories.yaml`` nombra en ``countries_source`` una fuente de ``kind: reference``.
Sus archivos de ``data/raw/<id>/`` se reconocen por su estructura, no por su nombre:

- CLDR, nombres de territorios en español (``main.es.localeDisplayNames.territories``):
  el nombre común de cada país («Somalia», «Kazajistán», «Vietnam»).
- CLDR, tabla de códigos (``supplemental.codeMappings``): ISO 3166 alfa-2 → alfa-3.
- Banco Mundial, lista de países (``[meta, filas]``, en español o en inglés): los nombres
  oficiales («República Federal de Somalia», «West Bank and Gaza») y las economías que
  CLDR no codifica (Kosovo, ``XKX``). Los nombres en inglés sirven para reconocer los
  territorios de las fuentes que usan códigos propios (el FMI publica Kosovo como ``KOS``).
- Wikidata, consulta SPARQL de los códigos ISO alfa-3 con su nombre en español
  (``results.bindings``): añade los Estados que ya no existen (URSS, Yugoslavia,
  Checoslovaquia) sin quitar nombres a los países actuales.

Cada país que no está en ``territories.yaml`` entra con su nombre común y, como sinónimos,
las variantes de CLDR y el nombre oficial del Banco Mundial. Lo escrito a mano manda:
``territories.yaml`` añade sinónimos, rupturas y agregados, y un sinónimo automático que
coincide con otro territorio se descarta (p. ej. «Congo» queda para la República del Congo).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from memoria.contracts import TerritoryDef, TerritoryType
from memoria.contracts.catalog import normalize_text

# Códigos alfa-3 reservados para usos propios (QUU = Unión Europea, XKK…): no son países.
USER_ASSIGNED_ALPHA3 = re.compile(r"^(Q[M-Z]|X|AA|ZZ)")
MIN_SYNONYM_CHARS = 4  # variantes generadas: «era», «car» o «tan» son palabras corrientes
# Palabras de forma de Estado que se quitan del principio del nombre oficial para obtener
# el nombre corto («República Federativa Socialista de Yugoslavia» → «Yugoslavia»).
STATE_FORM_WORDS = {
    "republica", "republicas", "federativa", "federal", "socialista", "socialistas",
    "popular", "democratica", "islamica", "arabe", "union", "reino", "estado", "estados",
    "federados", "federacion", "principado", "gran", "ducado", "sultanato", "emirato",
    "cooperativa", "plurinacional", "bolivariana", "unida", "independiente", "de", "del",
    "la", "las", "los", "el", "y",
}  # fmt: skip


@dataclass
class ReferenceCountry:
    """País leído de la fuente de referencia."""

    code: str
    name: str
    synonyms: list[str] = field(default_factory=list)
    historical: bool = False  # solo en Wikidata: nunca quita nombres a un país actual
    iso2: str | None = None


def _short_and_acronym(name: str, acronym: bool) -> list[str]:
    """Nombre corto sin la forma de Estado y siglas de los nombres largos:
    «República Federativa Socialista de Yugoslavia» → Yugoslavia, RFSY;
    «Unión de Repúblicas Socialistas Soviéticas» → URSS."""
    words = name.split()
    out = []
    rest = list(words)
    while rest and normalize_text(rest[0]) in STATE_FORM_WORDS:
        rest.pop(0)
    if rest and len(rest) < len(words) and rest[0][:1].isupper():
        out.append(" ".join(rest))
    capitals = [w for w in words if w[:1].isupper()]
    if acronym and len(capitals) >= 4 and len(capitals) == len([w for w in words if len(w) > 3]):
        out.append("".join(w[0] for w in capitals).upper())
    return out


def _variants(name: str, acronym: bool = False) -> list[str]:
    """«Myanmar (Birmania)» → Myanmar, Birmania; «Congo, República del» → República del Congo;
    más el nombre corto y, si ``acronym``, las siglas (ver :func:`_short_and_acronym`).

    Las variantes generadas con menos de ``MIN_SYNONYM_CHARS`` letras o con puntos
    («U.S.») se descartan; el nombre original se conserva siempre."""
    out = [name]
    paren = re.fullmatch(r"(.+?)\s*\((.+)\)", name)
    if paren:
        out += [paren.group(1), paren.group(2)]
    comma = re.fullmatch(r"([^,]+),\s*(.+)", name)
    if comma:
        out += [f"{comma.group(2)} {comma.group(1)}", comma.group(1)]
    out += [v for o in list(out) for v in _short_and_acronym(o, acronym)]
    seen: set[str] = set()
    result = []
    for i, v in enumerate(v.strip() for v in out):
        generated_ok = len(v) >= MIN_SYNONYM_CHARS and "." not in v
        if v and (i == 0 or generated_ok) and normalize_text(v) not in seen:
            seen.add(normalize_text(v))
            result.append(v)
    return result


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def read_reference_countries(raw_dir: Path) -> list[ReferenceCountry]:
    """Países de los archivos de ``raw_dir``; lista vacía si la carpeta no existe."""
    names: dict[str, str] = {}
    alt: dict[str, list[str]] = {}
    alpha3: dict[str, str] = {}
    worldbank: list[dict] = []
    wikidata: dict[str, list[str]] = {}
    for path in sorted(raw_dir.glob("*.json")) if raw_dir.is_dir() else []:
        data = _read_json(path)
        if isinstance(data, dict) and "main" in data:
            for locale in data["main"].values():
                for key, value in locale["localeDisplayNames"]["territories"].items():
                    base, _, variant = key.partition("-alt-")
                    if variant:
                        alt.setdefault(base, []).append(value)
                    else:
                        names[base] = value
        elif isinstance(data, dict) and "supplemental" in data:
            for iso2, codes in data["supplemental"].get("codeMappings", {}).items():
                if len(iso2) == 2 and codes.get("_alpha3"):
                    alpha3[iso2] = codes["_alpha3"]
        elif isinstance(data, list) and len(data) == 2 and isinstance(data[1], list):
            worldbank += [r for r in data[1] if (r.get("region") or {}).get("id") != "NA"]
        elif isinstance(data, dict) and "results" in data:
            for row in data["results"].get("bindings", []):
                value = {k: v.get("value", "") for k, v in row.items()}
                terms = wikidata.setdefault(value.get("code", ""), [])
                terms += [value.get("es", ""), value.get("en", "")]
                terms += value.get("aliases", "").split("|")

    countries: dict[str, ReferenceCountry] = {}
    for iso2, name in names.items():
        code = alpha3.get(iso2)
        if code and not USER_ASSIGNED_ALPHA3.match(code):
            alts = [a for a in alt.get(iso2, []) if len(a) >= MIN_SYNONYM_CHARS]  # no «RU»
            synonyms = _variants(name)[1:] + [v for a in alts for v in _variants(a)]
            countries[code] = ReferenceCountry(code, name, synonyms, iso2=iso2)
    for row in worldbank:
        code, official = row["id"], row["name"].strip()
        iso2 = row.get("iso2Code") or None
        if code in countries:
            countries[code].synonyms += _variants(official)
            countries[code].iso2 = countries[code].iso2 or iso2
        else:
            variants = _variants(official)
            countries[code] = ReferenceCountry(code, variants[0], variants[1:], iso2=iso2)
    for code, terms in sorted(wikidata.items()):
        terms = [t for t in terms if t]
        if len(code) != 3 or not terms or code in countries or USER_ASSIGNED_ALPHA3.match(code):
            continue
        variants = [v for t in terms for v in _variants(t, acronym=True)]
        countries[code] = ReferenceCountry(code, variants[0], variants[1:], historical=True)
    current = [c for c in countries.values() if not c.historical]
    historical = [c for c in countries.values() if c.historical]
    return sorted(current, key=lambda c: c.code) + sorted(historical, key=lambda c: c.code)


def merge_countries(
    territories: list[TerritoryDef], reference: list[ReferenceCountry]
) -> list[TerritoryDef]:
    """Los territorios escritos a mano más los países de referencia que faltan.

    Prioridad de los términos: ``territories.yaml`` > nombres comunes de los países
    actuales > sus sinónimos > Estados históricos. Un sinónimo automático que ya pertenece
    a otro territorio, o que comparten dos países del mismo nivel, se descarta: es ambiguo.
    """
    owner: dict[str, str] = {}
    for ter in territories:
        for term in (ter.code, ter.name_es, *ter.synonyms_es):
            owner.setdefault(normalize_text(term), ter.code)
    for country in reference:  # los códigos ISO son siempre de su país
        owner.setdefault(normalize_text(country.code), country.code)
    by_code = {t.code: t for t in territories}
    added: list[TerritoryDef] = []
    for level in (False, True):  # primero los países actuales, después los históricos
        countries = [c for c in reference if c.historical == level]
        for country in countries:
            if not country.historical:
                owner.setdefault(normalize_text(country.name), country.code)
        claims: dict[str, set[str]] = {}
        for country in countries:
            for term in (
                country.synonyms
                if not country.historical
                else [
                    country.name,
                    *country.synonyms,
                ]
            ):
                claims.setdefault(normalize_text(term), set()).add(country.code)

        def free(term: str, code: str, claims: dict[str, set[str]] = claims) -> bool:
            key = normalize_text(term)
            return owner.get(key, code) == code and claims.get(key, {code}) == {code}

        for country in countries:
            terms: list[str] = []
            for i, term in enumerate((country.name, *country.synonyms)):
                key = normalize_text(term)
                own_name = i == 0 and not country.historical and owner.get(key) == country.code
                if key not in {normalize_text(t) for t in terms} and (
                    own_name or free(term, country.code)
                ):
                    terms.append(term)
            manual = by_code.get(country.code)
            if manual is not None:
                known = {
                    normalize_text(t) for t in (manual.code, manual.name_es, *manual.synonyms_es)
                }
                new = [t for t in terms if normalize_text(t) not in known]
                by_code[country.code] = manual.model_copy(
                    update={
                        "synonyms_es": [*manual.synonyms_es, *new],
                        "iso2": manual.iso2 or country.iso2,
                    }
                )
                continue
            if not terms or (country.historical and terms[0] != country.name):
                continue  # un Estado histórico cuyo nombre ya es de un país actual se omite
            for term in terms:
                owner.setdefault(normalize_text(term), country.code)
            added.append(
                TerritoryDef(
                    code=country.code,
                    name_es=terms[0],
                    type=TerritoryType.country,
                    iso2=country.iso2,
                    synonyms_es=terms[1:],
                    notes="Generado desde la fuente de referencia de países"
                    + (" (Estado que ya no existe)" if country.historical else ""),
                )
            )
    return [by_code[t.code] for t in territories] + added
