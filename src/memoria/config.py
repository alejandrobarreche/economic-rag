"""Carga y validación de la configuración del proyecto.

Toda la configuración se lee con :func:`get_settings`. Las rutas se resuelven respecto a
la raíz del proyecto (la carpeta que contiene ``config/settings.yaml``), nunca respecto
al directorio actual. La raíz puede fijarse con la variable de entorno ``MEMORIA_ROOT``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PrivateAttr, ValidationError

from memoria.contracts import (
    AnswerLanguage,
    AnswerTemplates,
    AuditConfig,
    Catalog,
    EpisodeDef,
    ExportConfig,
    Glossary,
    IndicatorDef,
    Measure,
    ModelCatalog,
    PriceBasis,
    SourceRecord,
    TerritoryDef,
    normalize_text,
)
from memoria.countries import merge_countries, read_reference_countries

ROOT_ENV_VAR = "MEMORIA_ROOT"
SETTINGS_RELPATH = Path("config") / "settings.yaml"


class ConfigError(ValueError):
    """Error de configuración con un mensaje legible."""


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectSettings(_Section):
    """Rutas y alcance temporal del proyecto."""

    data_dir: str = Field(description="Carpeta de datos, relativa a la raíz del proyecto")
    year_min: int = Field(description="Primer año del alcance del asistente")


class ChunkingSettings(_Section):
    """Fragmentación del texto."""

    strategy: str = Field(
        description="Fragmentador registrado: structured | markdown_sections | recursive"
    )
    chunk_size: int = Field(gt=0, description="Tamaño máximo del fragmento en caracteres")
    chunk_overlap: int = Field(ge=0, description="Solapamiento entre fragmentos en caracteres")
    context_header: bool = Field(
        default=True, description="Indexar con título, sección y páginas delante del texto"
    )
    drop_boilerplate: bool = Field(
        default=True, description="Quitar líneas que se repiten en muchas páginas (sellos, pies)"
    )
    min_section_chars: int = Field(
        default=300, ge=0, description="Secciones más cortas se unen a la siguiente"
    )
    table_max_chars: int = Field(
        default=3000, gt=0, description="Tablas más largas se parten por filas con su cabecera"
    )


class EmbeddingsSettings(_Section):
    """Modelo de embeddings."""

    provider: str = Field(description="Embedder registrado: sentence_transformers | fake")
    model: str = Field(description="Nombre del modelo de embeddings")
    query_prefix: str = Field(
        default="", description="Prefijo o instrucción para las consultas (e5, Qwen3)"
    )
    passage_prefix: str = Field(default="", description="Prefijo para los pasajes (e5)")
    batch_size: int = Field(default=32, gt=0, description="Tamaño de lote")
    max_seq_length: int | None = Field(
        default=None, gt=0, description="Tokens máximos por texto; None = el del modelo"
    )
    normalize: bool = Field(default=True, description="Normalizar los vectores a norma 1")


class VectorStoreSettings(_Section):
    """Almacén vectorial."""

    provider: str = Field(description="Almacén vectorial registrado: qdrant_local")


class IndexingSettings(_Section):
    """Configuración que determina el índice (y su hash)."""

    chunking: ChunkingSettings
    embeddings: EmbeddingsSettings
    vector_store: VectorStoreSettings


def _yaml_off(value: Any) -> Any:
    """YAML lee «off» sin comillas como ``False``."""
    return "off" if value is False else value


CacheMode = Annotated[Literal["read_write", "write", "off"], BeforeValidator(_yaml_off)]
CACHE_HELP = (
    "read_write (usa lo guardado sin llamar a la API y guarda lo nuevo) | "
    "write (llama siempre y guarda; lo guardado solo se usa si la API falla) | off"
)


class RerankerSettings(_Section):
    """Reordenación con un cross-encoder."""

    enabled: bool = Field(description="Activar el reranker")
    provider: str = Field(
        default="cross_encoder", description="Reranker registrado: cross_encoder | api"
    )
    model: str = Field(description="Modelo del reranker")
    candidates: int = Field(
        default=30, gt=0, description="Candidatos de la fusión que se reordenan"
    )
    english_query: bool = Field(
        default=False,
        description="Reordenar los fragmentos en inglés con la consulta en inglés "
        "(text_query(english=True)): una llamada más por subpregunta",
    )
    api_key_env: str = Field(default="LLM_API_KEY", description="Variable con la clave (api)")
    base_url_env: str = Field(default="LLM_BASE_URL", description="Variable con la URL (api)")
    timeout_s: int = Field(default=30, gt=0, description="Tiempo máximo por llamada (api)")
    max_retries: int = Field(default=3, ge=0, description="Reintentos ante 429 y 5xx (api)")
    cache: CacheMode = Field(
        default="off", description="Caché de puntuaciones en data/cache/rerank/: " + CACHE_HELP
    )


class GateSettings(_Section):
    """Umbrales de la puerta de suficiencia."""

    min_dense_similarity: float = Field(description="Similitud densa mínima de un fragmento")
    min_rerank_score: float = Field(description="Puntuación mínima del reranker")
    min_rerank_ratio: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Fracción mínima de la mejor puntuación del reranker en la subpregunta",
    )
    strong_rerank_score: float | None = Field(
        default=None,
        description="Puntuación desde la que no se aplica min_rerank_ratio",
    )
    require_dense_with_rerank: bool = Field(
        default=False,
        description="Con reranker, exigir también min_dense_similarity (doble llave)",
    )
    min_evidence_per_subquestion: int = Field(ge=1, description="Fragmentos mínimos")
    min_period_coverage: float = Field(ge=0, le=1, description="Fracción de años con dato")


class ConflictSettings(_Section):
    """Detección de discrepancias entre fuentes."""

    rel_tolerance: float = Field(ge=0, description="Diferencia relativa tolerada")


class RetrievalSettings(_Section):
    """Recuperación híbrida y puerta."""

    top_k_dense: int = Field(gt=0, description="Candidatos de la búsqueda densa")
    top_k_bm25: int = Field(gt=0, description="Candidatos de BM25")
    rrf_k: int = Field(gt=0, description="Constante k de Reciprocal Rank Fusion")
    top_k_final: int = Field(gt=0, description="Fragmentos tras la fusión")
    neighbor_top_n: int = Field(
        default=0,
        ge=0,
        description="Mejores evidencias de texto de cada subpregunta que llevan el fragmento "
        "anterior y el siguiente del documento como contexto",
    )
    max_per_document: int | None = Field(
        default=None, gt=0, description="Máximo de fragmentos de un mismo documento en top_k_final"
    )
    dedup_similarity: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Similitud coseno entre fragmentos a partir de la cual se tratan como "
        "copia; el peor se anota como fuente concordante. None = sin quitar duplicados",
    )
    section_passages: int = Field(
        default=0,
        ge=0,
        description="Al comparar episodios, pasajes que añade como máximo la búsqueda propia de "
        "cada apartado (search_query en answer_templates.yaml) y episodio. 0 = desactivada",
    )
    reranker: RerankerSettings
    gate: GateSettings
    conflicts: ConflictSettings
    high_inflation_pct: float = Field(
        gt=0, description="Inflación anual (%) desde la que se avisa de no leer cifras nominales"
    )


class PipelineSettings(_Section):
    """Flujo de respuesta."""

    interpreter: str = Field(description="Intérprete registrado: heuristic | llm")
    max_draft_retries: int = Field(ge=0, description="Reintentos de redacción")
    semantic_check: bool = Field(description="Comprobación semántica con el LLM")
    save_traces: bool = Field(description="Guardar trazas en data/traces/")
    save_prompts: bool = Field(
        default=True, description="Guardar en la traza el prompt completo de cada llamada"
    )
    answer_language: AnswerLanguage = Field(
        default=AnswerLanguage.es,
        description="Idioma de la redacción (es | en); la abstención va siempre en español",
    )
    rescue_claims: bool = Field(
        default=False,
        description="Reescribir con el LLM (tarea rewrite) las afirmaciones que solo fallan la "
        "comprobación semántica, en vez de eliminarlas",
    )
    max_rows_to_llm: int | None = Field(
        default=None,
        gt=0,
        description="Filas de una evidencia de datos a partir de las cuales al LLM solo van "
        "las estadísticas y los años clave; None = todas",
    )
    replay_on_failure: bool = Field(
        default=False,
        description="Si el LLM o el reranker fallan (429, red, timeout), usar la respuesta "
        "guardada en data/cache/ para la misma entrada",
    )
    llm_fallback: bool = Field(
        default=True,
        description="Si el LLM falla y no hay respuesta guardada, responder solo con las "
        "evidencias (cifras calculadas y pasajes citados) y un aviso, en vez de un error",
    )


class LLMSettings(_Section):
    """El único LLM del proyecto."""

    provider: str = Field(description="none | fake | proveedor registrado")
    model: str | None = Field(default=None, description="Modelo del proveedor")
    temperature: float = Field(default=0, description="Temperatura")
    max_output_tokens: int = Field(default=2000, gt=0, description="Tokens máximos de salida")
    timeout_s: int = Field(default=60, gt=0, description="Tiempo máximo por llamada")
    api_key_env: str = Field(default="LLM_API_KEY", description="Variable con la clave de API")
    base_url_env: str = Field(
        default="LLM_BASE_URL", description="Variable con la URL base (openai_compatible)"
    )
    base_url: str | None = Field(
        default=None, description="URL del servidor si no hay variable (ollama, por ejemplo)"
    )
    response_format: str = Field(
        default="json_schema", description="Salida estructurada: json_schema | json_object | none"
    )
    reasoning_effort: str | None = Field(
        default=None, description="Razonamiento: disabled | low | medium | high | null"
    )
    max_retries: int = Field(default=3, ge=0, description="Reintentos ante 429 y 5xx")
    retry_backoff_s: float = Field(default=2.0, ge=0, description="Espera inicial entre reintentos")
    cache: CacheMode = Field(
        default="off", description="Caché de respuestas en data/cache/llm/: " + CACHE_HELP
    )


class TextRepairSettings(_Section):
    """Reparación de caracteres no reconocidos (``\ufffd``) al extraer texto."""

    method: str = Field(default="rules", description="Reparador registrado: none | rules | llm")
    provider: str = Field(default="ollama", description="Proveedor de LLM, si method es llm")
    model: str | None = Field(default=None, description="Modelo, si method es llm")
    base_url: str | None = Field(default=None, description="URL del servidor local")
    context_chars: int = Field(default=60, gt=0, description="Caracteres de contexto por lado")
    timeout_s: int = Field(default=30, gt=0, description="Tiempo máximo por llamada")


class SuggestSettings(_Section):
    """Preguntas sugeridas (``memoria suggest``)."""

    span_years: int = Field(
        default=30,
        gt=0,
        description="Años de las preguntas cuantitativas, hasta el último con datos",
    )


class IngestSettings(_Section):
    """Ingesta."""

    text_repair: TextRepairSettings = Field(default_factory=TextRepairSettings)


class Settings(_Section):
    """Configuración completa (``config/settings.yaml``)."""

    project: ProjectSettings
    indexing: IndexingSettings
    retrieval: RetrievalSettings
    pipeline: PipelineSettings
    llm: LLMSettings
    ingest: IngestSettings = Field(default_factory=IngestSettings)
    suggest: SuggestSettings = Field(default_factory=SuggestSettings)

    _root: Path = PrivateAttr(default=Path("."))

    @property
    def root(self) -> Path:
        """Raíz del proyecto al que pertenece esta configuración."""
        return self._root

    @property
    def paths(self) -> ProjectPaths:
        """Rutas del proyecto."""
        return ProjectPaths.from_root(self._root, self.project.data_dir)


@dataclass(frozen=True)
class ProjectPaths:
    """Rutas absolutas derivadas de la raíz del proyecto."""

    root: Path
    config: Path
    prompts: Path
    data: Path
    raw: Path
    interim: Path
    index_root: Path
    traces: Path
    chats: Path
    cache: Path
    reviews: Path
    warehouse: Path
    eval: Path
    docs: Path
    inbox: Path
    page_reviews: Path

    @classmethod
    def from_root(cls, root: Path, data_dir: str = "data") -> ProjectPaths:
        data = root / data_dir
        return cls(
            root=root,
            config=root / "config",
            prompts=root / "config" / "prompts",
            data=data,
            raw=data / "raw",
            interim=data / "interim",
            index_root=data / "index",
            traces=data / "traces",
            chats=data / "chats",
            cache=data / "cache",
            reviews=data / "reviews",
            warehouse=data / "warehouse.duckdb",
            eval=root / "eval",
            docs=root / "docs",
            inbox=root / "bandeja",
            page_reviews=root / "eval" / "page_reviews.jsonl",
        )


def resolve_root(root: Path | str | None = None) -> Path:
    """Raíz del proyecto: argumento, ``MEMORIA_ROOT``, repo del paquete o directorio actual."""
    candidates: list[Path] = []
    if root is not None:
        candidates.append(Path(root))
    elif os.environ.get(ROOT_ENV_VAR):
        candidates.append(Path(os.environ[ROOT_ENV_VAR]))
    else:
        candidates.append(Path(__file__).resolve().parents[2])
        cwd = Path.cwd().resolve()
        candidates.extend([cwd, *cwd.parents])
    for candidate in candidates:
        if (candidate / SETTINGS_RELPATH).is_file():
            return candidate.resolve()
    raise ConfigError(
        f"No encuentro {SETTINGS_RELPATH} en {candidates[0]}. "
        f"Ejecuta desde el proyecto o define {ROOT_ENV_VAR}."
    )


def read_yaml(path: Path) -> Any:
    """Lee un YAML y devuelve su contenido."""
    if not path.is_file():
        raise ConfigError(f"No existe el archivo {path}")
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _apply_override(data: dict[str, Any], override: str) -> None:
    if "=" not in override:
        raise ConfigError(f"Sobrescritura mal formada «{override}»: usa clave.anidada=valor")
    key, raw_value = override.split("=", 1)
    parts = [p for p in key.strip().split(".") if p]
    if not parts:
        raise ConfigError(f"Sobrescritura sin clave: «{override}»")
    node: Any = data
    for i, part in enumerate(parts):
        if not isinstance(node, dict) or part not in node:
            path = ".".join(parts[: i + 1])
            raise ConfigError(f"Clave de configuración inexistente: «{path}» (en «{override}»)")
        if i == len(parts) - 1:
            node[part] = yaml.safe_load(raw_value) if raw_value.strip() else ""
        else:
            node = node[part]


def get_settings(overrides: list[str] | None = None, root: Path | str | None = None) -> Settings:
    """Carga ``config/settings.yaml``, aplica las sobrescrituras ``clave.anidada=valor``
    (valores interpretados como YAML) y devuelve la configuración validada."""
    project_root = resolve_root(root)
    raw = read_yaml(project_root / SETTINGS_RELPATH)
    try:
        settings = Settings.model_validate(raw)
    except Exception as exc:
        raise ConfigError(f"{SETTINGS_RELPATH} no es válido:\n{exc}") from exc
    if overrides:
        data = settings.model_dump(mode="json")
        for override in overrides:
            _apply_override(data, override)
        try:
            settings = Settings.model_validate(data)
        except Exception as exc:
            raise ConfigError(f"Sobrescrituras no válidas {overrides}:\n{exc}") from exc
    settings._root = project_root
    return settings


def _short_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def settings_hash(settings: Settings) -> str:
    """Hash corto (12 caracteres) de toda la configuración."""
    return _short_hash(settings.model_dump(mode="json"))


def index_hash(settings: Settings) -> str:
    """Hash corto de la sección ``indexing``: da nombre a ``data/index/<hash>/``."""
    return _short_hash(settings.indexing.model_dump(mode="json"))


def index_dir(settings: Settings) -> Path:
    """Carpeta del índice correspondiente a la configuración."""
    return settings.paths.index_root / index_hash(settings)


# --- Catálogos, fuentes y plantillas -------------------------------------------------

CATALOG_FILES = {
    "indicators": "indicators.yaml",
    "territories": "territories.yaml",
    "episodes": "episodes.yaml",
    "places": "places.yaml",
}
OPTIONAL_CATALOGS = {"places"}


def _config_path(root: Path | str | None, filename: str) -> Path:
    return resolve_root(root) / "config" / filename


def source_indicators_path(settings: Settings, source_id: str) -> Path:
    """``data/interim/indicators/<id>.json``: indicadores propios de una fuente tabular,
    creados en la ingesta desde sus metadatos (series sin ``indicator_map``)."""
    return settings.paths.interim / "indicators" / f"{source_id}.json"


def load_catalog(root: Path | str | None = None) -> Catalog:
    """Carga los catálogos de indicadores, territorios y episodios.

    Lo que se deduce de las fuentes no se escribe a mano:

    - Los países salen de la fuente de referencia que nombra ``countries_source`` en
      ``territories.yaml`` (ver :mod:`memoria.countries`): el YAML solo añade sinónimos,
      rupturas y agregados. Un nombre de ``places.yaml`` que ya es territorio se omite.
    - Los indicadores propios de cada fuente activa (``source_indicators_path``) se suman a
      los de ``indicators.yaml``, que reúne los comunes a varias fuentes.
    """
    data: dict[str, Any] = {}
    countries_source: str | None = None
    for key, filename in CATALOG_FILES.items():
        path = _config_path(root, filename)
        if key in OPTIONAL_CATALOGS and not path.is_file():
            continue
        content = read_yaml(path) or {}
        data[key] = content.get(key, [])
        if key == "territories":
            countries_source = content.get("countries_source")
    settings = get_settings(root=root)
    if countries_source:
        territories = [TerritoryDef.model_validate(t) for t in data["territories"]]
        raw_dir = settings.paths.raw / countries_source
        data["territories"] = merge_countries(territories, read_reference_countries(raw_dir))
        terms = {
            normalize_text(term)
            for t in data["territories"]
            for term in (t.code, t.name_es, *t.synonyms_es)
        }
        data["places"] = [p for p in data.get("places", []) if normalize_text(p) not in terms]
    active = {s.id for s in load_sources(root) if s.status == "active"}
    for source_id in sorted(active):
        path = source_indicators_path(settings, source_id)
        if path.is_file():
            data["indicators"] = [
                *data["indicators"],
                *json.loads(path.read_text(encoding="utf-8")),
            ]
    return Catalog.model_validate(data)


def load_sources(root: Path | str | None = None) -> list[SourceRecord]:
    """Carga el inventario de ``config/sources.yaml``."""
    content = read_yaml(_config_path(root, "sources.yaml")) or {}
    return [SourceRecord.model_validate(item) for item in content.get("sources") or []]


def get_source(source_id: str, root: Path | str | None = None) -> SourceRecord:
    """Fuente por id; error claro si no existe."""
    for source in load_sources(root):
        if source.id == source_id:
            return source
    raise ConfigError(f"La fuente «{source_id}» no está en config/sources.yaml")


def load_templates(root: Path | str | None = None) -> AnswerTemplates:
    """Carga ``config/answer_templates.yaml``."""
    return AnswerTemplates.model_validate(read_yaml(_config_path(root, "answer_templates.yaml")))


def load_glossary(root: Path | str | None = None) -> Glossary:
    """Carga ``config/glossary.yaml`` (inglés → español)."""
    return Glossary.model_validate(read_yaml(_config_path(root, "glossary.yaml")))


def load_export_config(root: Path | str | None = None) -> ExportConfig:
    """Carga ``config/export.yaml`` (columnas del Excel de ``memoria export``)."""
    return ExportConfig.model_validate(read_yaml(_config_path(root, "export.yaml")))


def load_audit_config(root: Path | str | None = None) -> AuditConfig:
    """Carga ``config/audit.yaml`` (columnas del Excel de ``memoria eval --audit``)."""
    return AuditConfig.model_validate(read_yaml(_config_path(root, "audit.yaml")))


def load_models(root: Path | str | None = None) -> ModelCatalog:
    """Carga ``config/models.yaml`` (modelos que se pueden elegir en Botín)."""
    catalog = ModelCatalog.model_validate(read_yaml(_config_path(root, "models.yaml")))
    ids = [m.id for m in catalog.models]
    if len(set(ids)) != len(ids):
        raise ConfigError("config/models.yaml tiene ids de modelo repetidos")
    if catalog.default not in ids:
        raise ConfigError(f"config/models.yaml: no existe el modelo por defecto {catalog.default}")
    return catalog


PROMPT_SLOT_RE = re.compile(r"\{([a-z_]+)\}")


def _prompt_slots() -> dict[str, Callable[[Path | str | None], str]]:
    """Huecos ``{nombre}`` de los prompts y la función que da su texto."""
    from memoria.inventory import corpus_inventory

    return {"corpus_inventory": corpus_inventory}


def fill_prompt_slots(text: str, root: Path | str | None = None) -> str:
    """Sustituye los huecos conocidos (``{corpus_inventory}``) por su texto."""
    for name, fill in _prompt_slots().items():
        if f"{{{name}}}" in text:
            text = text.replace(f"{{{name}}}", fill(root))
    return text


def unfilled_slots(text: str) -> list[str]:
    """Huecos ``{nombre}`` que quedan en un prompt (los marcadores ``{{E1:…}}`` no lo son)."""
    return PROMPT_SLOT_RE.findall(text)


def load_system_prompt(name: str, root: Path | str | None = None) -> str:
    """Contexto común (``system.md``, con sus huecos rellenos) seguido de las instrucciones
    de la tarea ``name``."""
    text = f"{load_prompt('system', root).rstrip()}\n\n{load_prompt(name, root)}"
    return fill_prompt_slots(text, root)


def load_prompt(name: str, root: Path | str | None = None) -> str:
    """Texto de ``config/prompts/<name>.md``."""
    path = resolve_root(root) / "config" / "prompts" / f"{name}.md"
    if not path.is_file():
        raise ConfigError(f"No existe el prompt {path}")
    return path.read_text(encoding="utf-8")


# --- Comprobación del proyecto (memoria check) ---------------------------------------


@dataclass(frozen=True)
class ConfigProblem:
    """Error de configuración localizado en un archivo y un campo."""

    file: str
    field: str
    message: str


def _validation_problems(file: str, exc: ValidationError, prefix: str = "") -> list[ConfigProblem]:
    problems = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"])
        field = f"{prefix}.{loc}" if prefix and loc else (prefix or loc or "(raíz)")
        problems.append(ConfigProblem(file, field, err["msg"]))
    return problems


def check_project(root: Path | str | None = None) -> list[ConfigProblem]:
    """Valida settings, catálogos, fuentes, plantillas y prompts, y sus referencias cruzadas."""
    project_root = resolve_root(root)
    problems: list[ConfigProblem] = []

    settings_file = str(SETTINGS_RELPATH)
    settings: Settings | None = None
    try:
        settings = Settings.model_validate(read_yaml(project_root / SETTINGS_RELPATH))
    except ValidationError as exc:
        problems += _validation_problems(settings_file, exc)

    catalog: Catalog | None = None
    parts: dict[str, list[Any]] = {}
    for key, filename in CATALOG_FILES.items():
        file = f"config/{filename}"
        path = project_root / "config" / filename
        if key in OPTIONAL_CATALOGS and not path.is_file():
            parts[key] = []
            continue
        try:
            content = read_yaml(path) or {}
        except (ConfigError, yaml.YAMLError) as exc:
            problems.append(ConfigProblem(file, "(archivo)", str(exc)))
            continue
        if key == "places":
            items = content.get(key) or []
            parts[key] = [p for p in items if isinstance(p, str)]
            problems += [
                ConfigProblem(file, f"places[{i}]", "debe ser un nombre (texto)")
                for i, p in enumerate(items)
                if not isinstance(p, str)
            ]
            continue
        model = {"indicators": IndicatorDef, "territories": TerritoryDef, "episodes": EpisodeDef}
        valid = []
        for i, item in enumerate(content.get(key) or []):
            try:
                valid.append(model[key].model_validate(item))
            except ValidationError as exc:
                problems += _validation_problems(file, exc, f"{key}[{i}]")
        parts[key] = valid
    if len(parts) == len(CATALOG_FILES):
        try:
            catalog = Catalog.model_validate(parts)
        except ValidationError as exc:
            problems += _validation_problems("config/(catálogos)", exc)

    sources: list[SourceRecord] = []
    sources_file = "config/sources.yaml"
    try:
        content = read_yaml(project_root / "config" / "sources.yaml") or {}
        seen: set[str] = set()
        for i, item in enumerate(content.get("sources") or []):
            try:
                source = SourceRecord.model_validate(item)
            except ValidationError as exc:
                problems += _validation_problems(sources_file, exc, f"sources[{i}]")
                continue
            if source.id in seen:
                problems.append(ConfigProblem(sources_file, f"sources[{i}].id", "id repetido"))
            seen.add(source.id)
            sources.append(source)
    except (ConfigError, yaml.YAMLError) as exc:
        problems.append(ConfigProblem(sources_file, "(archivo)", str(exc)))

    try:
        load_templates(project_root)
    except (ConfigError, ValidationError, yaml.YAMLError) as exc:
        problems.append(ConfigProblem("config/answer_templates.yaml", "(archivo)", str(exc)))

    try:
        load_glossary(project_root)
    except (ConfigError, ValidationError, yaml.YAMLError) as exc:
        problems.append(ConfigProblem("config/glossary.yaml", "(archivo)", str(exc)))

    try:
        load_export_config(project_root)
    except (ConfigError, ValidationError, yaml.YAMLError) as exc:
        problems.append(ConfigProblem("config/export.yaml", "(archivo)", str(exc)))

    try:
        load_audit_config(project_root)
    except (ConfigError, ValidationError, yaml.YAMLError) as exc:
        problems.append(ConfigProblem("config/audit.yaml", "(archivo)", str(exc)))

    for prompt in ("system", "interpret", "draft", "semantic_check", "rewrite", "text_repair"):
        if not (project_root / "config" / "prompts" / f"{prompt}.md").is_file():
            problems.append(ConfigProblem(f"config/prompts/{prompt}.md", "(archivo)", "no existe"))

    if catalog is not None:
        problems += _cross_reference_problems(catalog, sources)
    if settings is not None:
        problems += _registry_problems(settings)
    return problems


def _cross_reference_problems(catalog: Catalog, sources: list[SourceRecord]) -> list[ConfigProblem]:
    problems: list[ConfigProblem] = []
    indicator_ids = {i.id for i in catalog.indicators}
    territory_codes = {t.code for t in catalog.territories}
    episode_ids = {e.id for e in catalog.episodes}
    for ind in catalog.indicators:
        if ind.weight_indicator and ind.weight_indicator not in indicator_ids:
            problems.append(
                ConfigProblem(
                    "config/indicators.yaml",
                    f"{ind.id}.weight_indicator",
                    f"«{ind.weight_indicator}» no existe",
                )
            )
    composite = {t.code for t in catalog.territories if t.components}
    for ter in catalog.territories:
        for member in ter.members:
            if member not in territory_codes:
                problems.append(
                    ConfigProblem(
                        "config/territories.yaml", f"{ter.code}.members", f"«{member}» no existe"
                    )
                )
        for comp in ter.components:
            if comp not in territory_codes or comp in composite:
                problems.append(
                    ConfigProblem(
                        "config/territories.yaml",
                        f"{ter.code}.components",
                        f"«{comp}» no existe o también tiene componentes",
                    )
                )
    for file, entries in (
        ("config/indicators.yaml", catalog.indicators),
        ("config/episodes.yaml", catalog.episodes),
    ):
        for entry in entries:
            if not entry.name_en or not entry.synonyms_en:
                problems.append(
                    ConfigProblem(file, f"{entry.id}.name_en", "faltan name_en o synonyms_en")
                )
    for ep in catalog.episodes:
        if ep.period[0] > ep.period[1]:
            problems.append(ConfigProblem("config/episodes.yaml", f"{ep.id}.period", "invertido"))
        for ev in ep.events:
            where = f"{ep.id}.events.{ev.id}"
            if ev.period[0] > ev.period[1]:
                problems.append(
                    ConfigProblem("config/episodes.yaml", f"{where}.period", "invertido")
                )
            for code in ev.territories:
                if catalog.territory(code) is None:
                    problems.append(
                        ConfigProblem(
                            "config/episodes.yaml", f"{where}.territories", f"«{code}» no existe"
                        )
                    )
    file = "config/sources.yaml"
    source_ids = {s.id for s in sources}
    for ter in catalog.territories:
        for sid in ter.source_codes:
            if sid not in source_ids:
                problems.append(
                    ConfigProblem(
                        "config/territories.yaml",
                        f"{ter.code}.source_codes",
                        f"fuente «{sid}» no existe",
                    )
                )
    downloads = {(s.id, d.filename) for s in sources for d in s.downloads}
    for src in sources:
        for d in src.downloads:
            if d.same_article and tuple(d.same_article.split(":", 1)) not in downloads:
                problems.append(
                    ConfigProblem(
                        file,
                        f"{src.id}.downloads.{d.filename}.same_article",
                        f"«{d.same_article}» no es ninguna descarga de sources.yaml",
                    )
                )
        for code in src.coverage.territories:
            if code not in territory_codes:
                problems.append(
                    ConfigProblem(file, f"{src.id}.coverage.territories", f"«{code}» no existe")
                )
        for ep_id in src.coverage.episodes:
            if ep_id not in episode_ids:
                problems.append(
                    ConfigProblem(file, f"{src.id}.coverage.episodes", f"«{ep_id}» no existe")
                )
        mapping = src.tabular_mapping
        if mapping is None:
            continue
        for code, ind_id in mapping.indicator_map.items():
            if ind_id not in indicator_ids:
                problems.append(
                    ConfigProblem(
                        file,
                        f"{src.id}.tabular_mapping.indicator_map.{code}",
                        f"indicador «{ind_id}» no existe",
                    )
                )
        for code, ter_code in mapping.territory_map.items():
            if ter_code not in territory_codes:
                problems.append(
                    ConfigProblem(
                        file,
                        f"{src.id}.tabular_mapping.territory_map.{code}",
                        f"territorio «{ter_code}» no existe",
                    )
                )
        for ind_id in mapping.unit_overrides | mapping.base_years:
            if ind_id not in indicator_ids:
                problems.append(
                    ConfigProblem(
                        file, f"{src.id}.tabular_mapping", f"indicador «{ind_id}» no existe"
                    )
                )
        for ind_id in set(mapping.indicator_map.values()):
            ind = catalog.indicator(ind_id)
            if (
                ind
                and ind.price_basis == PriceBasis.real
                and ind.measure != Measure.growth_rate
                and ind_id not in mapping.base_years
            ):
                problems.append(
                    ConfigProblem(
                        file,
                        f"{src.id}.tabular_mapping.base_years",
                        f"falta el año base de «{ind_id}» (indicador real)",
                    )
                )
    return problems


def _registry_problems(settings: Settings) -> list[ConfigProblem]:
    from memoria import registry

    file = str(SETTINGS_RELPATH)
    checks = [
        ("indexing.chunking.strategy", settings.indexing.chunking.strategy, registry.chunkers),
        ("indexing.embeddings.provider", settings.indexing.embeddings.provider, registry.embedders),
        (
            "indexing.vector_store.provider",
            settings.indexing.vector_store.provider,
            registry.vector_stores,
        ),
        ("pipeline.interpreter", settings.pipeline.interpreter, registry.interpreters),
        ("ingest.text_repair.method", settings.ingest.text_repair.method, registry.text_repairers),
    ]
    problems = [
        ConfigProblem(file, field, f"«{value}» no está registrado ({', '.join(reg.names())})")
        for field, value, reg in checks
        if value not in reg.names()
    ]
    llm_names = ["none", *registry.llm_providers.names()]
    if settings.llm.provider not in llm_names:
        problems.append(
            ConfigProblem(
                file,
                "llm.provider",
                f"«{settings.llm.provider}» no está registrado ({', '.join(llm_names)})",
            )
        )
    repair = settings.ingest.text_repair
    if repair.method == "llm" and repair.provider not in registry.llm_providers.names():
        problems.append(
            ConfigProblem(
                file,
                "ingest.text_repair.provider",
                f"«{repair.provider}» no está registrado "
                f"({', '.join(registry.llm_providers.names())})",
            )
        )
    return problems
