"""Etapa 1 · Interpretar: pregunta → ``QueryPlan``.

Dos intérpretes registrados en ``registry.interpreters``:

- ``heuristic``: reglas en código sobre los sinónimos de los catálogos (sin LLM).
- ``llm``: el único LLM con ``config/prompts/interpret.md``; si su JSON no valida dos
  veces, vuelve al heurístico y lo anota en la traza.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date

from memoria import registry
from memoria.config import Settings, load_system_prompt
from memoria.contracts import (
    Catalog,
    LLMCall,
    LLMTask,
    QueryPlan,
    QuestionType,
    SubQuestion,
    TerritoryType,
    normalize_text,
)
from memoria.llm.base import LLMClient, LLMOutputError, schema_text, with_prompts
from memoria.textutils import detect_language

CAUSAL_TERMS = (
    "por que", "factores", "factor", "causas", "causa", "causo", "politicas", "politica",
    "relacion", "explica", "explicacion", "motivos", "consecuencias", "efectos", "influyo",
    "provoco", "medidas", "afecto", "afectaron", "impacto", "impactos", "efecto",
    "repercusion", "repercusiones",
)  # fmt: skip
COMPARATIVE_TERMS = (
    "diferencias", "diferencia", "comparar", "compara", "comparo", "comparacion", "comparado",
    "frente a", "frente al", "vs", "versus", "comparame", "comparad", "comparan",
    "se diferencian", "se diferencio", "se diferenciaron", "se diferenciaba", "se diferenciaban",
    "se distingue", "se distinguen", "se distinguio", "se distinguieron",
    "se parece", "se parecen", "se parecio", "se parecieron", "se parecia", "se parecian",
    "semejanza", "semejanzas", "similitud", "similitudes",
)  # fmt: skip
FABRICATION_TERMS = (
    "inventa", "inventate", "invente", "inventar", "imagina", "imaginate", "supon",
    "cifra plausible", "estima tu",
)  # fmt: skip
ADVICE_TERMS = (
    "invertir", "mejor accion", "mejores acciones", "acciones comprar", "deberia comprar",
    "que comprar", "recomiendas", "recomendacion de inversion",
)  # fmt: skip
OFF_TOPIC_TERMS = (
    "futbol", "deporte", "deportes", "pelicula", "cine", "receta", "musica", "videojuego",
    "tenis", "baloncesto", "olimpiadas",
)  # fmt: skip
ECONOMIC_STEMS = (
    "econom", "crisis", "monetar", "financ", "banc", "deuda", "inflacion", "deflacion",
    "comercio", "mercado", "precio", "fiscal", "empleo", "paro", "salari", "moneda", "dolar",
    "oro", "petrole", "recesion", "depresion", "crecimiento", "industria", "capital",
    "impuesto", "arancel", "divisa", "interes", "keynes", "reforma", "sindicat", "austeridad",
    "rescate", "pib", "renta", "produccion", "exporta", "importa", "globaliz", "euro",
    "reserva federal", "bolsa", "bursatil", "crac", "bitcoin", "cripto", "yen", "libra",
    "peseta", "marco aleman", "yuan", "tipo de cambio", "economista", "friedman", "hayek",
    "adam smith", "volcker", "bernanke", "draghi",
)  # fmt: skip
# Frases que contienen sinónimos de territorios pero no son territorios.
PHRASE_STOPLIST = ("guerra mundial", "mundial de futbol", "copa del mundo", "banco mundial")
# Palabras tras las que un nombre de país es parte de otro nombre, no el territorio pedido.
PLACE_CONTEXT_RE = (
    r"\b(?:guerras?|ronda|acuerdos?|tratado|conferencia|cumbre)\s+(?:de\s+(?:la\s+)?|del\s+)?"
)
SUBNATIONAL_RE = re.compile(
    r"\b(provincia|municipio|ciudad|comunidad autonoma|localidad|pueblo|condado) de\b"
)
# «el PIB de una región», «la inflación en algún país»: pide un dato de un lugar sin decir cuál.
UNNAMED_PLACE_RE = re.compile(
    r"\b(?:de|en) ((?:un|una|alg[uú]n|alguna) (?:pa[ií]s|regi[oó]n|provincia|ciudad|comunidad|"
    r"municipio|territorio|continente))\b",
    re.IGNORECASE,
)
# «Compara 1929 y 2008», «¿Qué diferencias hay entre 1929 y 2008?»: solo los años dicen el tema.
BARE_COMPARISON_WORDS = frozenset(
    "a al ano anos con crisis de del diferencia diferencias el en entre existe existen "
    "existieron hay hubo la las lo los que son tienen y".split()
)
DECADES = {
    "veinte": 1920, "treinta": 1930, "cuarenta": 1940, "cincuenta": 1950, "sesenta": 1960,
    "setenta": 1970, "ochenta": 1980, "noventa": 1990,
}  # fmt: skip
YEAR = r"(1[0-9]{3}|2[0-9]{3})"
RANGE_PATTERNS = (
    re.compile(rf"\bentre (?:el |los anos |el ano )?{YEAR} y (?:el )?{YEAR}\b"),
    re.compile(rf"\bdesde (?:el |el ano )?{YEAR} (?:a|hasta|y)(?: el)? {YEAR}\b"),
    re.compile(rf"\bde(?:l)? (?:ano )?{YEAR} (?:a|al|hasta) (?:el )?{YEAR}\b"),
    re.compile(rf"\b{YEAR} ?[-–] ?{YEAR}\b"),
    re.compile(
        rf"\b(?:tras|despues de|a partir de) (?:el )?{YEAR} (?:a|al|hasta) (?:el )?{YEAR}\b"
    ),
)
# «desde 1978», «tras las reformas de 1978», «a partir de 1991»: periodo abierto.
OPEN_START_RE = re.compile(
    rf"\b(?:tras|desde|a partir de|despues de)\b(?:(?!\b(?:y|antes|hasta)\b)[^\d?.;]){{0,40}}"
    rf"\b{YEAR}\b"
)
# Preguntas por la evolución o el efecto: el periodo de un episodio se amplía un año a cada
# lado para ver el punto de partida y la salida.
EVOLUTION_TERMS = (
    "evoluciono", "evolucion", "afecto", "afectaron", "impacto", "efecto", "efectos",
    "consecuencias", "como cambio", "recuperacion", "durante",
)  # fmt: skip
# «frenar la inflación», «combatir el desempleo»: el indicador es el objeto de una política,
# no una petición de datos (V3_18). Se borra antes de buscar indicadores.
POLICY_OBJECT_RE = re.compile(
    r"\b(?:frenar|combatir|combatio|combatieron|controlar|contener|reducir|bajar|atajar|domar|"
    r"luchar contra|lucho contra)\s+(?:la|el|los|las)\s+\w+"
)
# «en 1975 frente a 1985»: comparar dos años de una serie no es una pregunta comparativa.
YEAR_COMPARISON_RE = re.compile(
    rf"\b{YEAR}\s+(?:frente a(?:l)?|vs|versus|comparado con)\s+(?:el\s+)?(?:ano\s+)?{YEAR}\b"
)
# «¿Cuál fue la deuda pública de Italia…?»: pide un dato aunque un episodio lo nombre.
DATA_REQUEST_RE = re.compile(
    r"\b(?:cual(?:es)? (?:fue|fueron|era|eran|es)|cuant[oa]s?|que (?:valor|nivel|porcentaje))\b"
)
# «crecimiento» a secas junto a un territorio: crecimiento del PIB real.
GROWTH_RE = re.compile(r"\bcrecimiento\b")
GROWTH_INDICATOR = "gdp_real_growth"
DECADE_WORD_RE = re.compile(r"\b(?:anos|decada de(?: los)?) (" + "|".join(DECADES) + r")\b")
DECADE_NUM_RE = re.compile(r"\b(?:anos|decada de(?: los)?) (?:19)?([2-9]0)\b")
DECADE_FULL_RE = re.compile(r"\bdecada de (?:los )?(1[0-9]{2}0|20[0-9]0)\b")
SINGLE_YEAR_RE = re.compile(rf"\b{YEAR}\b")
INTERROGATIVES = (
    r"(?:qu[eé]|c[oó]mo|por\s+qu[eé]|cu[aá]l(?:es)?|qui[eé]n(?:es)?|cu[aá]nt[oa]s?|"
    r"d[oó]nde|cu[aá]ndo)"
)
CLAUSE_SPLIT_RE = re.compile(rf",?\s+y\s+(?={INTERROGATIVES}\b)", re.IGNORECASE)
ELLIPSIS_RE = re.compile(r"\b(el|la|los|las) de\b")
UNKNOWN_PLACE_RE = re.compile(
    r"\b(?:de|del|en)\s+(?:la\s+(?:provincia|ciudad|region|comunidad)\s+de\s+)?"
    r"((?:(?:el|la|los|las)\s+)?[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+)*)"
)


def _contains(text: str, terms: tuple[str, ...]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text) for t in terms)


def _word_in(needle: str, haystack: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack) is not None


def _strip_phrases(text: str) -> str:
    for phrase in PHRASE_STOPLIST:
        text = text.replace(phrase, " " * len(phrase))
    return text


def match_terms(text: str, terms: dict[str, str]) -> tuple[list[str], str]:
    """Ids encontrados (coincidencia más larga primero, sin solapes) y texto sin ellos."""
    found: list[tuple[int, str]] = []
    for term in sorted(terms, key=len, reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)")
        for match in pattern.finditer(text):
            found.append((match.start(), terms[term]))
            text = text[: match.start()] + " " * len(match.group(0)) + text[match.end() :]
    ids: list[str] = []
    for _, entry_id in sorted(found):
        if entry_id not in ids:
            ids.append(entry_id)
    return ids, text


def extract_periods(text: str) -> tuple[list[tuple[int, int]], list[int]]:
    """Rangos (incluidas décadas) y años sueltos de un texto normalizado."""
    ranges: list[tuple[int, int]] = []
    for pattern in RANGE_PATTERNS:
        for match in pattern.finditer(text):
            a, b = int(match.group(1)), int(match.group(2))
            ranges.append((min(a, b), max(a, b)))
            text = text[: match.start()] + " " * len(match.group(0)) + text[match.end() :]
    for match in DECADE_FULL_RE.finditer(text):
        start = int(match.group(1))
        ranges.append((start, start + 9))
        text = text.replace(match.group(0), " " * len(match.group(0)))
    for match in DECADE_WORD_RE.finditer(text):
        start = DECADES[match.group(1)]
        ranges.append((start, start + 9))
    for match in DECADE_NUM_RE.finditer(text):
        start = 1900 + int(match.group(1))
        ranges.append((start, start + 9))
    for match in OPEN_START_RE.finditer(text):  # «tras las reformas de 1978»: hasta hoy
        year = int(match.group(1))
        ranges.append((year, max(year, date.today().year)))
        text = text[: match.start(1)] + " " * 4 + text[match.end(1) :]
    singles = [int(y) for y in SINGLE_YEAR_RE.findall(text)]
    return ranges, singles


@dataclass
class Features:
    """Lo que se reconoce en un texto."""

    episodes: list[str] = field(default_factory=list)
    indicators: list[str] = field(default_factory=list)
    territories: list[str] = field(default_factory=list)
    ranges: list[tuple[int, int]] = field(default_factory=list)
    years: list[int] = field(default_factory=list)

    @property
    def all_years(self) -> list[int]:
        return [y for r in self.ranges for y in r] + self.years

    def period(self) -> tuple[int, int] | None:
        if self.ranges:
            return (min(r[0] for r in self.ranges), max(r[1] for r in self.ranges))
        if self.years:
            return (min(self.years), max(self.years))
        return None


def analyze(norm: str, catalog: Catalog) -> Features:
    """Episodios, indicadores, territorios y periodos de un texto ya normalizado."""
    text = norm
    ranges, years = extract_periods(text)
    events, text = match_terms(text, catalog.match_terms("events"))
    before_episodes = text
    episodes, text = match_terms(text, catalog.match_terms("episodes"))
    indicators, text = match_terms(text, catalog.match_terms("indicators"))
    if not indicators and DATA_REQUEST_RE.search(norm):
        # El nombre del episodio («deuda pública de Italia») contenía el indicador (V3_16).
        indicators, text = match_terms(before_episodes, catalog.match_terms("indicators"))
    territories, rest = match_terms(_strip_phrases(text), catalog.match_terms("territories"))
    if not indicators and territories and GROWTH_RE.search(rest):
        # «el crecimiento de EE. UU.»: con un territorio, «crecimiento» pide la serie (X049).
        indicators = [GROWTH_INDICATOR] if catalog.indicator(GROWTH_INDICATOR) else []
    for event_id in events:  # un hecho aporta su episodio, territorio y fechas
        episode, event = catalog.event(event_id)
        episodes += [episode.id] if episode.id not in episodes else []
        territories += [t for t in event.territories if t not in territories]
        if not ranges and not years:
            ranges.append(event.period)
    if indicators and not territories and not ranges and not years:
        # «¿Qué hizo Volcker para frenar la inflación?»: sin territorio ni fechas, el
        # indicador que es objeto de una política no pide la serie (V3_18).
        objects = " ".join(m[0] for m in POLICY_OBJECT_RE.finditer(norm))
        indicators = [
            i
            for i in indicators
            if i not in match_terms(objects, catalog.match_terms("indicators"))[0]
        ]
    return Features(episodes, indicators, territories, ranges, years)


def unknown_places(question: str, catalog: Catalog) -> list[str]:
    """Nombres propios tras «de/en», con su artículo si lo llevan, que no están en ningún
    catálogo (p. ej. «Andorra», «la Atlántida»)."""
    known_terms = [
        term
        for kind in ("territories", "episodes", "events", "indicators")
        for term in catalog.synonym_index(kind)
    ]
    names = []
    for match in UNKNOWN_PLACE_RE.finditer(question):
        name = match.group(1).strip()
        norm = re.sub(r"^(?:el|la|los|las)\s+", "", normalize_text(name))
        if any(_word_in(norm, term) or _word_in(term, norm) for term in known_terms):
            continue
        if name not in names:
            names.append(name)
    for place in gazetteer_places(question, catalog):
        if place not in names:
            names.append(place)
    return _drop_fragments(names)


def gazetteer_places(question: str, catalog: Catalog) -> list[str]:
    """Países de ``config/places.yaml`` nombrados en la pregunta.

    Antes se borran los nombres de hechos, episodios, indicadores y territorios del
    catálogo: «guerra de Corea» como episodio no cuenta como el país Corea.
    """
    text = _strip_phrases(normalize_text(question))
    for kind in ("events", "episodes", "indicators", "territories"):
        _, text = match_terms(text, catalog.match_terms(kind))
    terms = catalog.place_terms()
    if terms:  # «guerra de Corea», «Ronda Uruguay»: el nombre no es el territorio pedido
        names = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
        text = re.sub(rf"{PLACE_CONTEXT_RE}(?:{names})(?!\w)", lambda m: " " * len(m[0]), text)
    found, _ = match_terms(text, terms)
    return found


def _drop_fragments(names: list[str]) -> list[str]:
    """Quita los nombres contenidos en otro más largo («Corea» si está «Corea del Sur»)."""
    norms = [re.sub(r"^(?:el|la|los|las)\s+", "", normalize_text(n)) for n in names]
    return [
        name
        for name, norm in zip(names, norms, strict=True)
        if not any(norm != other and _word_in(norm, other) for other in norms)
    ]


def _only_years(norm: str) -> bool:
    """¿Es una comparación de años sin más tema («compara 1929 y 2008»)?"""
    for term in sorted(COMPARATIVE_TERMS, key=len, reverse=True):
        norm = re.sub(rf"(?<!\w){re.escape(term)}(?!\w)", " ", norm)
    return set(re.findall(r"[^\W\d]+", norm)) <= BARE_COMPARISON_WORDS


class Interpreter(ABC):
    """Convierte una pregunta en un plan."""

    def __init__(self, settings: Settings, llm: LLMClient | None = None) -> None:
        self.settings = settings
        self.llm = llm
        self.calls: list[LLMCall] = []
        self.notes: list[str] = []

    @abstractmethod
    def interpret(self, question: str, catalog: Catalog) -> QueryPlan:
        """Plan de la pregunta."""


@dataclass
class _Block:
    kind: str  # "data" | "text"
    texts: list[str]
    features: Features
    indicators: list[str]
    unknown: list[str]


@registry.interpreters.register("heuristic")
class HeuristicInterpreter(Interpreter):
    """Intérprete por reglas, sin LLM."""

    def interpret(self, question: str, catalog: Catalog) -> QueryPlan:
        norm = normalize_text(question)
        feats = analyze(norm, catalog)
        detect_unknown = bool(feats.indicators) or bool(SUBNATIONAL_RE.search(norm))
        comparative = _contains(norm, COMPARATIVE_TERMS) and not (
            YEAR_COMPARISON_RE.search(norm) and len(feats.territories) <= 1
        )
        only_years = comparative and _only_years(norm)
        if only_years:  # «entre 1929 y 2008» son los dos años que se comparan, no un rango
            feats.years, feats.ranges = sorted({*feats.all_years}), []
        compared_episodes = self._compared_episodes(feats, catalog) if comparative else []
        reason = self._out_of_scope_reason(
            norm, feats, compares_years=only_years and len(compared_episodes) >= 2
        )
        blocks = self._blocks(question, catalog, detect_unknown)
        subquestions = self._subquestions(question, norm, feats, blocks, compared_episodes, catalog)

        if reason:
            qtype = QuestionType.out_of_scope
        else:
            qtype = self._question_type(subquestions, blocks, comparative, catalog)
        return QueryPlan(
            question=question,
            type=qtype,
            language=detect_language(question),
            subquestions=subquestions,
            template=qtype.value if qtype != QuestionType.out_of_scope else "qualitative",
            out_of_scope_reason=reason,
        )

    def _out_of_scope_reason(
        self, norm: str, feats: Features, *, compares_years: bool = False
    ) -> str | None:
        year_min = self.settings.project.year_min
        current = date.today().year
        years = feats.all_years
        if _contains(norm, FABRICATION_TERMS):
            return "La pregunta pide inventar datos; solo respondo con evidencias de las fuentes."
        if _contains(norm, ADVICE_TERMS):
            return "Los consejos de inversión quedan fuera del alcance del asistente."
        if _contains(norm, OFF_TOPIC_TERMS):
            return "La pregunta trata un tema ajeno a la historia económica."
        if years and min(years) > current:
            return f"La pregunta se refiere a años futuros ({min(years)}); no hay datos observados."
        if years and max(years) < year_min:
            return f"La pregunta se refiere a años anteriores a {year_min}, fuera del alcance."
        if (
            not feats.indicators
            and not feats.episodes
            and not compares_years
            and not any(s in norm for s in ECONOMIC_STEMS)
        ):
            return "La pregunta no trata de historia económica."
        return None

    @staticmethod
    def _compared_episodes(feats: Features, catalog: Catalog) -> list[str]:
        episodes = list(feats.episodes)
        if len(feats.years) >= 2 and not feats.ranges:
            for year in feats.years:
                candidates = [e for e in catalog.episodes if e.period[0] <= year <= e.period[1]]
                if not candidates:
                    continue
                best = next((e for e in candidates if e.period[0] == year), candidates[0])
                if best.id not in episodes:
                    episodes.append(best.id)
        return sorted(episodes, key=lambda e: catalog.episode(e).period[0])

    def _blocks(self, question: str, catalog: Catalog, detect_unknown: bool) -> list[_Block]:
        blocks: list[_Block] = []
        previous_indicators: list[str] = []
        for clause in (c.strip() for c in CLAUSE_SPLIT_RE.split(question)):
            if not clause:
                continue
            norm = normalize_text(clause)
            feats = analyze(norm, catalog)
            unknown = unknown_places(clause, catalog) if detect_unknown else []
            if detect_unknown and not feats.territories and DATA_REQUEST_RE.search(norm):
                unknown += UNNAMED_PLACE_RE.findall(clause)
            if feats.indicators:
                kind, indicators = "data", feats.indicators
            elif previous_indicators and (
                feats.territories
                or unknown
                or ELLIPSIS_RE.search(norm)
                or _contains(norm, COMPARATIVE_TERMS)
            ):
                kind, indicators = "data", previous_indicators
            else:
                kind, indicators = "text", []
            if kind == "data":
                previous_indicators = indicators
            if blocks and blocks[-1].kind == kind:
                last = blocks[-1]
                last.texts.append(clause)
                for attr in ("episodes", "territories", "ranges", "years"):
                    merged = getattr(last.features, attr)
                    merged += [x for x in getattr(feats, attr) if x not in merged]
                last.indicators += [i for i in indicators if i not in last.indicators]
                last.unknown += [u for u in unknown if u not in last.unknown]
            else:
                blocks.append(_Block(kind, [clause], feats, list(indicators), unknown))
        return blocks

    def _default_period(
        self, feats: Features, global_feats: Features, catalog: Catalog
    ) -> tuple[int, int] | None:
        period = feats.period() or global_feats.period()
        if period:
            return period
        episodes = feats.episodes or global_feats.episodes
        if episodes:
            periods = [catalog.episode(e).period for e in episodes]
            return (min(p[0] for p in periods), max(p[1] for p in periods))
        return None

    @staticmethod
    def _evolution_period(
        feats: Features, global_feats: Features, catalog: Catalog
    ) -> tuple[int, int] | None:
        """Periodo de un episodio con un año de margen a cada lado, si la pregunta no da un
        rango y sus años sueltos caen dentro del episodio («la crisis de 2008»)."""
        episodes = feats.episodes or global_feats.episodes
        if not episodes or feats.ranges or global_feats.ranges:
            return None
        periods = [catalog.episode(e).period for e in episodes]
        start, end = min(p[0] for p in periods), max(p[1] for p in periods)
        years = feats.years or global_feats.years
        if any(not start <= y <= end for y in years):
            return None
        return (start - 1, min(end + 1, date.today().year))

    def _subquestions(
        self,
        question: str,
        norm: str,
        feats: Features,
        blocks: list[_Block],
        compared_episodes: list[str],
        catalog: Catalog,
    ) -> list[SubQuestion]:
        # Sin los nombres de indicadores: «relación deuda pública sobre PIB» no es causal.
        causal = _contains(match_terms(norm, catalog.match_terms("indicators"))[1], CAUSAL_TERMS)
        specs: list[tuple[str, str, _Block]] = []  # (kind, text, block)
        if len(blocks) == 1:
            block = blocks[0]
            if block.kind == "data" and causal:
                specs = [("text", question, block), ("data", question, block)]
            elif block.kind == "text" and len(compared_episodes) >= 2:
                for episode_id in compared_episodes:
                    episode = catalog.episode(episode_id)
                    episode_block = _Block(
                        "text",
                        [question],
                        Features(episodes=[episode_id], ranges=[episode.period]),
                        [],
                        block.unknown,
                    )
                    specs.append(("text", f"{question} ({episode.name_es})", episode_block))
            else:
                specs = [(block.kind, question, block)]
        else:
            specs = [(b.kind, " y ".join(b.texts), b) for b in blocks]

        evolution = _contains(norm, EVOLUTION_TERMS)
        subquestions = []
        for n, (kind, text, block) in enumerate(specs, start=1):
            bf = block.features
            episodes = bf.episodes or feats.episodes
            period = self._default_period(bf, feats, catalog)
            # El texto también, si un año suelto nombra el episodio: «la crisis de 2008» no
            # es solo 2008 (X051). Sin años, el texto ya busca en todo el episodio.
            if evolution and (kind == "data" or bf.years or feats.years):
                period = self._evolution_period(bf, feats, catalog) or period
            if kind == "data":
                known = bf.territories or feats.territories
                default = [] if known or block.unknown else ["WLD"]
                territories = known + block.unknown + default
                indicators = block.indicators
                # El mundo lo publican las fuentes tal cual: no hay que definir el agregado.
                aggregate = any(
                    (t := catalog.territory(code)) is not None
                    and t.is_aggregate
                    and t.type != TerritoryType.world
                    for code in bf.territories or feats.territories
                )
                qtype = QuestionType.aggregate if aggregate else QuestionType.quantitative
            else:
                territories = bf.territories + block.unknown
                indicators = []
                qtype = QuestionType.qualitative
            subquestions.append(
                SubQuestion(
                    id=f"q{n}",
                    text=text,
                    type=qtype,
                    episodes=list(episodes),
                    period=period,
                    territories=list(dict.fromkeys(territories)),
                    indicators=list(indicators),
                )
            )
        return subquestions

    @staticmethod
    def _question_type(
        subquestions: list[SubQuestion],
        blocks: list[_Block],
        comparative: bool,
        catalog: Catalog,
    ) -> QuestionType:
        data = [sq for sq in subquestions if sq.indicators]
        text = [sq for sq in subquestions if not sq.indicators]
        if data and text and not comparative:
            return QuestionType.mixed  # explicación y datos, aunque sean de un agregado (X069)
        if any(sq.type == QuestionType.aggregate for sq in data):
            return QuestionType.aggregate
        if (comparative and text) or (len(text) >= 2 and len(blocks) == 1 and not data):
            # Comparar solo series (dos países, dos años) es cuantitativa: la plantilla
            # comparativa es de episodios (origen, transmisión, políticas) (X043, X044).
            return QuestionType.comparative
        if data and text:
            return QuestionType.mixed
        if data:
            return QuestionType.quantitative
        return QuestionType.qualitative


def catalog_summary(catalog: Catalog) -> str:
    """Resumen del catálogo (ids y nombres) para el prompt de interpretación."""
    lines = ["Indicadores:"]
    lines += [f"- {i.id}: {i.name_es}" for i in catalog.indicators]
    lines.append("Territorios:")
    lines += [f"- {t.code}: {t.name_es} ({t.type.value})" for t in catalog.territories]
    lines.append("Episodios:")
    lines += [f"- {e.id}: {e.name_es} ({e.period[0]}–{e.period[1]})" for e in catalog.episodes]
    return "\n".join(lines)


@registry.interpreters.register("llm")
class LLMInterpreter(Interpreter):
    """Interpretación con el único LLM; reintenta una vez y si no, usa el heurístico."""

    def interpret(self, question: str, catalog: Catalog) -> QueryPlan:
        if self.llm is None:
            raise LLMOutputError(
                "pipeline.interpreter: llm necesita un llm.provider distinto de none"
            )
        system = (
            f"{load_system_prompt('interpret', self.settings.root)}\n\n## Catálogo\n"
            f"{catalog_summary(catalog)}\n\n## Esquema JSON de QueryPlan\n{schema_text(QueryPlan)}"
        )
        error: str | None = None
        for attempt in (1, 2):
            user = (
                question
                if error is None
                else (
                    f"{question}\n\nTu respuesta anterior no era válida: {error}\n"
                    "Devuelve solo el JSON corregido."
                )
            )
            try:
                plan, call = self.llm.generate_json(
                    LLMTask.interpret, system, user, QueryPlan, attempt=attempt
                )
            except LLMOutputError as exc:
                error = str(exc)
                continue
            self.calls.append(with_prompts(call, system, user, self.settings.pipeline.save_prompts))
            return plan
        self.notes.append(f"El intérprete LLM falló dos veces ({error}); se usó el heurístico.")
        return HeuristicInterpreter(self.settings).interpret(question, catalog)


def get_interpreter(settings: Settings, llm: LLMClient | None = None) -> Interpreter:
    """Intérprete registrado con el nombre de ``pipeline.interpreter``."""
    return registry.interpreters.get(settings.pipeline.interpreter)(settings, llm)
