"""Reparación de caracteres que la extracción no reconoció (``\\ufffd``, «�»).

Algunos PDF dibujan comillas, guiones o viñetas con fuentes que no dicen a qué carácter
Unicode corresponden; Docling los deja como «�». Cada «�» se sustituye por **un único
carácter** de :data:`ALLOWED`, así que la longitud del texto no cambia, ``page_spans``
sigue valiendo y cada sustitución se puede deshacer con ``Document.text_repairs``.

Reparadores registrados en ``registry.text_repairers`` (``ingest.text_repair.method``):

- ``none``: no toca el texto.
- ``rules``: reglas por contexto (cifras, apóstrofos, viñetas, comillas).
- ``llm``: un modelo local elige el carácter de la lista cerrada; si no responde o elige
  algo fuera de la lista, se usan las reglas. Queda marcado ``method: llm`` y el modelo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from memoria import registry
from memoria.config import Settings, load_prompt
from memoria.contracts import (
    REPAIR_CHARS,
    CharRepair,
    CharRepairAnswer,
    CharRepairRequest,
    Document,
    LLMTask,
    RepairMethod,
)

REPLACEMENT_CHAR = "�"
MARK = "⟦?⟧"
ALLOWED = list(REPAIR_CHARS)
BULLET_PREFIX_RE = re.compile(r"(?:^|\n)[ \t]*(?:[-*+][ \t]*)?$")
CONTRACTION_ENDINGS = ("s", "t", "d", "m", "ll", "re", "ve")
QUOTE_LOOKBACK = 200


def _is_opening(text: str, j: int) -> bool:
    before = text[j - 1] if j > 0 else " "
    after = text[j + 1] if j + 1 < len(text) else " "
    return (before.isspace() or before in "([") and after.isalnum()


def _is_closing(text: str, j: int) -> bool:
    before = text[j - 1] if j > 0 else " "
    after = text[j + 1] if j + 1 < len(text) else " "
    return (before.isalnum() or before in ".,;:!?") and not after.isalnum()


def _inside_quote(text: str, i: int) -> bool:
    """Hay unas comillas abiertas y sin cerrar en el mismo párrafo antes de ``i``."""
    start = max(0, i - QUOTE_LOOKBACK)
    paragraph = text.rfind("\n\n", start, i)
    start = paragraph + 2 if paragraph >= 0 else start
    open_quote = False
    for j in range(start, i):
        if text[j] in '“"' + REPLACEMENT_CHAR and _is_opening(text, j):
            open_quote = True
        elif text[j] in '”"' + REPLACEMENT_CHAR and _is_closing(text, j):
            open_quote = False
    return open_quote


def rule_char(text: str, i: int) -> str:
    """Carácter más probable para el «�» de ``text[i]`` según su contexto."""
    prev = text[i - 1] if i > 0 else "\n"
    nxt = text[i + 1] if i + 1 < len(text) else "\n"
    if prev.isdigit() and nxt.isdigit():
        return "–"
    if BULLET_PREFIX_RE.search(text[max(0, i - 8) : i]) and nxt in " \t":
        return "•"
    if prev.isalpha() and nxt.isalpha():
        after = re.match(r"[A-Za-z]+", text[i + 1 :])
        word = after.group(0).lower() if after else ""
        return "’" if word in CONTRACTION_ENDINGS else "—"
    if prev.isspace() and nxt.isspace():
        return "—"
    if (prev.isspace() or prev in "([—–-") and nxt.isalnum():
        return "“"
    if prev.isalpha() and not nxt.isalnum():
        # «banks’ lending» frente a «“Latin America” refers»: depende de si hay comillas abiertas
        return "”" if _inside_quote(text, i) else "’"
    if (prev.isalnum() or prev in ".,;:!?") and (nxt.isspace() or nxt in ".,;:!?)"):
        return "”"
    return "’"


def context_window(text: str, i: int, chars: int) -> str:
    """Texto alrededor de ``text[i]`` con el carácter marcado como ⟦?⟧."""
    return f"{text[max(0, i - chars) : i]}{MARK}{text[i + 1 : i + 1 + chars]}"


@dataclass
class RepairResult:
    """Documentos reparados y cuántas sustituciones hizo cada método."""

    documents: list[Document]
    by_method: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


class Repairer:
    """Interfaz: elige el carácter de cada «�» de un texto."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.warnings: list[str] = []

    def choose(self, text: str, i: int) -> CharRepair | None:
        """Sustitución para ``text[i]`` o ``None`` para dejarlo como está."""
        raise NotImplementedError


@registry.text_repairers.register("none")
class NoRepair(Repairer):
    """No toca el texto."""

    def choose(self, text: str, i: int) -> CharRepair | None:
        return None


@registry.text_repairers.register("rules")
class RuleRepairer(Repairer):
    """Reglas por contexto, sin modelo."""

    def choose(self, text: str, i: int) -> CharRepair | None:
        return CharRepair(position=i, char=rule_char(text, i), method=RepairMethod.rules)


@registry.text_repairers.register("llm")
class LLMRepairer(Repairer):
    """Un modelo local elige el carácter entre :data:`ALLOWED`; si falla, reglas."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        from memoria.llm.base import LLMError

        cfg = settings.ingest.text_repair
        llm_settings = settings.llm.model_copy(
            update={
                "provider": cfg.provider,
                "model": cfg.model,
                "base_url": cfg.base_url,
                "temperature": 0,
                "max_output_tokens": 20,
                "timeout_s": cfg.timeout_s,
            }
        )
        repair_settings = settings.model_copy(update={"llm": llm_settings})
        self.context_chars = cfg.context_chars
        self.system = load_prompt("text_repair", settings.root)
        self.cache: dict[str, str | None] = {}
        self.available = True
        try:
            self.llm = registry.llm_providers.get(cfg.provider)(repair_settings)
        except LLMError as exc:
            self._disable(str(exc))

    def _disable(self, reason: str) -> None:
        self.available = False
        self.warnings.append(f"Reparación con LLM desactivada, se usan reglas: {reason}")

    def choose(self, text: str, i: int) -> CharRepair | None:
        from memoria.llm.base import LLMError, LLMOutputError

        if self.available:
            context = context_window(text, i, self.context_chars)
            if context not in self.cache:
                request = CharRepairRequest(context=context, allowed=ALLOWED)
                try:
                    answer, _ = self.llm.generate_json(
                        LLMTask.text_repair,
                        self.system,
                        request.model_dump_json(),
                        CharRepairAnswer,
                    )
                    self.cache[context] = answer.char if answer.char in ALLOWED else None
                except LLMOutputError:
                    self.cache[context] = None
                except LLMError as exc:
                    self._disable(str(exc))
                    self.cache[context] = None
            char = self.cache[context]
            if char is not None:
                return CharRepair(
                    position=i, char=char, method=RepairMethod.llm, model=self.llm.model
                )
        return CharRepair(position=i, char=rule_char(text, i), method=RepairMethod.rules)


def repair_document(doc: Document, repairer: Repairer) -> Document:
    """Sustituye cada «�» del documento; los que ya estaban reparados se conservan."""
    if REPLACEMENT_CHAR not in doc.text_md:
        return doc
    text = doc.text_md
    chars = list(text)
    repairs = list(doc.text_repairs)
    for match in re.finditer(REPLACEMENT_CHAR, text):
        repair = repairer.choose(text, match.start())
        if repair is not None:
            chars[repair.position] = repair.char
            repairs.append(repair)
    repairs.sort(key=lambda r: r.position)
    return doc.model_copy(update={"text_md": "".join(chars), "text_repairs": repairs})


def repair_documents(settings: Settings, documents: list[Document]) -> RepairResult:
    """Repara los documentos con el reparador configurado."""
    if not any(REPLACEMENT_CHAR in d.text_md for d in documents):
        return RepairResult(documents=documents)
    method = settings.ingest.text_repair.method
    repairer = registry.text_repairers.get(method)(settings)
    repaired = [repair_document(d, repairer) for d in documents]
    by_method: dict[str, int] = {}
    for before, after in zip(documents, repaired, strict=True):
        for repair in after.text_repairs[len(before.text_repairs) :]:
            by_method[repair.method.value] = by_method.get(repair.method.value, 0) + 1
    return RepairResult(documents=repaired, by_method=by_method, warnings=repairer.warnings)


def undo_repairs(doc: Document, method: RepairMethod | None = None) -> Document:
    """Deshace las sustituciones (todas o solo las de ``method``)."""
    chars = list(doc.text_md)
    kept = []
    for repair in doc.text_repairs:
        if method is None or repair.method == method:
            chars[repair.position] = REPLACEMENT_CHAR
        else:
            kept.append(repair)
    return doc.model_copy(update={"text_md": "".join(chars), "text_repairs": kept})
