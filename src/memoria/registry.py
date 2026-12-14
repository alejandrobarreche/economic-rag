"""Registros por nombre de las implementaciones alternativas.

Cada familia (adaptadores, fragmentadores, embedders…) tiene su registro. Una
alternativa nueva es una clase registrada con ``@registro.register("nombre")`` y la
configuración la elige por ese nombre.
"""

from collections.abc import Callable


class RegistryError(KeyError):
    """Nombre no registrado."""


class Registry[T]:
    """Registro genérico de implementaciones por nombre."""

    def __init__(self, kind: str) -> None:
        self.kind = kind
        self._items: dict[str, T] = {}

    def register(self, name: str) -> Callable[[T], T]:
        """Decorador que registra una implementación con ``name``."""

        def decorator(obj: T) -> T:
            if name in self._items and self._items[name] is not obj:
                raise ValueError(f"{self.kind}: el nombre «{name}» ya está registrado")
            self._items[name] = obj
            return obj

        return decorator

    def get(self, name: str) -> T:
        """Devuelve la implementación registrada con ``name``."""
        _load_builtin_implementations()
        if name not in self._items:
            raise RegistryError(
                f"{self.kind}: «{name}» no está registrado. Registrados: {', '.join(self.names())}"
            )
        return self._items[name]

    def names(self) -> list[str]:
        """Nombres registrados, ordenados."""
        _load_builtin_implementations()
        return sorted(self._items)


adapters: Registry[type] = Registry("adapters")
chunkers: Registry[type] = Registry("chunkers")
embedders: Registry[type] = Registry("embedders")
vector_stores: Registry[type] = Registry("vector_stores")
interpreters: Registry[type] = Registry("interpreters")
llm_providers: Registry[type] = Registry("llm_providers")
text_repairers: Registry[type] = Registry("text_repairers")
rerankers: Registry[type] = Registry("rerankers")

_BUILTIN_MODULES = (
    "memoria.ingest.adapters.text",
    "memoria.ingest.adapters.tabular",
    "memoria.ingest.adapters.pdf",
    "memoria.indexing.chunking",
    "memoria.indexing.embeddings",
    "memoria.indexing.vector_store",
    "memoria.pipeline.interpret",
    "memoria.llm.fake",
    "memoria.llm.ollama",
    "memoria.llm.openai_compatible",
    "memoria.pipeline.rerank",
    "memoria.ingest.repair",
)
_loaded = False


def _load_builtin_implementations() -> None:
    """Importa los módulos que registran las implementaciones incluidas."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    import importlib

    for module in _BUILTIN_MODULES:
        importlib.import_module(module)
