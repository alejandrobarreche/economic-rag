"""Creación del único LLM a partir de la configuración."""

from __future__ import annotations

from dotenv import load_dotenv

from memoria import registry
from memoria.config import Settings
from memoria.llm.base import LLMClient, LLMError


def get_llm(settings: Settings) -> LLMClient | None:
    """``none`` → ``None``; cualquier otro nombre → proveedor registrado.

    Antes carga ``.env`` de la raíz del proyecto para que el proveedor encuentre su clave.
    Lo devuelve envuelto en la caché (``llm.cache``) y el modo repetición.
    """
    provider = settings.llm.provider
    if provider == "none":
        return None
    load_dotenv(settings.root / ".env", override=False)
    names = registry.llm_providers.names()
    if provider not in names:
        raise LLMError(
            f"Proveedor de LLM desconocido «{provider}». Registrados: none, {', '.join(names)}"
        )
    from memoria.cache import wrap_llm

    return wrap_llm(registry.llm_providers.get(provider)(settings), settings)
