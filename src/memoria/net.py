"""Peticiones HTTP a APIs externas con reintentos ante límites de uso y caídas.

Lo usan el LLM y el reranker por API. Las claves van en cabeceras y nunca se escriben
en los mensajes de error.
"""

from __future__ import annotations

import os
import time

import httpx

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}


class APIError(RuntimeError):
    """Error al llamar a una API externa."""


def env_value(name: str, what: str) -> str:
    """Valor de una variable de entorno obligatoria (cargada desde ``.env``)."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise APIError(f"Falta {what}: define {name} en .env")
    return value


def _wait_s(response: httpx.Response | None, attempt: int, backoff_s: float) -> float:
    if response is not None:
        retry_after = response.headers.get("retry-after", "")
        if retry_after.replace(".", "", 1).isdigit():
            return min(float(retry_after), 60.0)
    return backoff_s * 2 ** (attempt - 1)


def post_json(
    client: httpx.Client,
    url: str,
    body: dict,
    *,
    api_key: str,
    timeout_s: float,
    max_retries: int,
    backoff_s: float,
) -> dict:
    """POST con JSON; reintenta ``max_retries`` veces ante 429, 5xx y errores de red."""
    headers = {"Authorization": f"Bearer {api_key}"}
    last = ""
    for attempt in range(1, max_retries + 2):
        response: httpx.Response | None = None
        try:
            response = client.post(url, json=body, headers=headers, timeout=timeout_s)
        except httpx.TransportError as exc:
            last = f"sin respuesta ({type(exc).__name__})"
        else:
            if response.status_code == 200:
                try:
                    return response.json()
                except ValueError as exc:
                    raise APIError(f"{url} devolvió algo que no es JSON") from exc
            last = f"HTTP {response.status_code}: {response.text[:300]}"
            if response.status_code not in RETRY_STATUS:
                break
        if attempt <= max_retries:
            time.sleep(_wait_s(response, attempt, backoff_s))
    raise APIError(f"{url} falló: {last}")
