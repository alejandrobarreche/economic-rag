"""Carga y validación de la configuración del proyecto.

Toda la configuración se lee con :func:`get_settings`. Las rutas se resuelven respecto a
la raíz del proyecto (la carpeta que contiene ``config/settings.yaml``), nunca respecto
al directorio actual. La raíz puede fijarse con la variable de entorno ``MEMORIA_ROOT``.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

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

    strategy: str = Field(description="Fragmentador registrado: recursive | markdown_sections")
    chunk_size: int = Field(gt=0, description="Tamaño máximo del fragmento en caracteres")
    chunk_overlap: int = Field(ge=0, description="Solapamiento entre fragmentos en caracteres")


class EmbeddingsSettings(_Section):
    """Modelo de embeddings."""

    provider: str = Field(description="Embedder registrado: sentence_transformers | fake")
    model: str = Field(description="Nombre del modelo de embeddings")
    query_prefix: str = Field(default="", description="Prefijo para las consultas (e5)")
    passage_prefix: str = Field(default="", description="Prefijo para los pasajes (e5)")
    batch_size: int = Field(default=32, gt=0, description="Tamaño de lote")
    normalize: bool = Field(default=True, description="Normalizar los vectores a norma 1")


class VectorStoreSettings(_Section):
    """Almacén vectorial."""

    provider: str = Field(description="Almacén vectorial registrado: qdrant_local")


class IndexingSettings(_Section):
    """Configuración que determina el índice (y su hash)."""

    chunking: ChunkingSettings
    embeddings: EmbeddingsSettings
    vector_store: VectorStoreSettings


class RerankerSettings(_Section):
    """Reordenación con un cross-encoder."""

    enabled: bool = Field(description="Activar el reranker")
    model: str = Field(description="Modelo cross-encoder de sentence-transformers")


class GateSettings(_Section):
    """Umbrales de la puerta de suficiencia."""

    min_dense_similarity: float = Field(description="Similitud densa mínima de un fragmento")
    min_rerank_score: float = Field(description="Puntuación mínima del reranker")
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
    reranker: RerankerSettings
    gate: GateSettings
    conflicts: ConflictSettings


class PipelineSettings(_Section):
    """Flujo de respuesta."""

    interpreter: str = Field(description="Intérprete registrado: heuristic | llm")
    max_draft_retries: int = Field(ge=0, description="Reintentos de redacción")
    semantic_check: bool = Field(description="Comprobación semántica con el LLM")
    save_traces: bool = Field(description="Guardar trazas en data/traces/")


class LLMSettings(_Section):
    """El único LLM del proyecto."""

    provider: str = Field(description="none | fake | proveedor registrado")
    model: str | None = Field(default=None, description="Modelo del proveedor")
    temperature: float = Field(default=0, description="Temperatura")
    max_output_tokens: int = Field(default=2000, gt=0, description="Tokens máximos de salida")
    timeout_s: int = Field(default=60, gt=0, description="Tiempo máximo por llamada")
    api_key_env: str = Field(default="LLM_API_KEY", description="Variable con la clave de API")


class Settings(_Section):
    """Configuración completa (``config/settings.yaml``)."""

    project: ProjectSettings
    indexing: IndexingSettings
    retrieval: RetrievalSettings
    pipeline: PipelineSettings
    llm: LLMSettings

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
    warehouse: Path
    eval: Path
    docs: Path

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
            warehouse=data / "warehouse.duckdb",
            eval=root / "eval",
            docs=root / "docs",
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
