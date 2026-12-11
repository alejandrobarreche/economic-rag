"""Descarga de fuentes (``memoria fetch``) a ``data/raw/<id>/`` con ``_meta.yaml``."""

from __future__ import annotations

import hashlib
import re
import tempfile
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
import yaml

from memoria.config import Settings, get_source
from memoria.constants import MAX_VERSIONED_BYTES, RAW_META_FILENAME
from memoria.contracts import RawFile, RawFileMeta, SourceOrigin, SourceRecord

# Pausa entre archivos de una misma fuente, para no saturar ni disparar bloqueos.
DOWNLOAD_PAUSE_S = 1.0
# Reintentos ante 429/503 (límite de peticiones), con la espera de Retry-After o creciente.
MAX_RETRIES = 3
RETRY_BASE_S = 5.0
RETRY_MAX_S = 60.0
RETRY_STATUS = {429, 503}
# Identificación genérica del cliente, sin datos personales.
USER_AGENT = "Mozilla/5.0 (compatible; memoria-economica/0.1; uso academico)"


class FetchError(RuntimeError):
    """Error al descargar una fuente."""


@dataclass
class FetchResult:
    """Resultado de una descarga."""

    source_id: str
    path: Path
    sha256: str
    bytes: int
    changed: bool
    warnings: list[str] = field(default_factory=list)
    skipped: bool = False


def _filename(source: SourceRecord, response: httpx.Response) -> str:
    disposition = response.headers.get("content-disposition", "")
    match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disposition)
    name = match.group(1) if match else Path(unquote(urlparse(str(response.url)).path)).name
    name = re.sub(r"[^\w.\-]", "_", name).strip("._")
    if not name or "." not in name:
        name = f"{source.id}.{source.format.value}"
    return name


def read_meta(raw_dir: Path) -> RawFileMeta | None:
    """Lee ``_meta.yaml`` si existe."""
    path = raw_dir / RAW_META_FILENAME
    if not path.is_file():
        return None
    return RawFileMeta.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def write_meta(raw_dir: Path, meta: RawFileMeta) -> None:
    """Escribe ``_meta.yaml``."""
    payload = meta.model_dump(mode="json")
    (raw_dir / RAW_META_FILENAME).write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def _ignore_large_file(root: Path, relpath: str) -> bool:
    gitignore = root / ".gitignore"
    lines = gitignore.read_text(encoding="utf-8").splitlines() if gitignore.exists() else []
    if relpath in lines:
        return False
    with gitignore.open("a", encoding="utf-8") as fh:
        fh.write(f"{relpath}\n")
    return True


class _RetryableError(Exception):
    """El servidor pidió esperar (429/503)."""

    def __init__(self, response: httpx.Response) -> None:
        super().__init__(response.status_code)
        self.response = response


def _retry_wait(response: httpx.Response, attempt: int) -> float:
    """Segundos de espera antes de reintentar: ``Retry-After`` o espera exponencial."""
    header = response.headers.get("retry-after", "")
    wait = float(header) if header.isdigit() else RETRY_BASE_S * 2**attempt
    return min(wait, RETRY_MAX_S)


def _download(
    http: httpx.Client, url: str, raw_dir: Path, source: SourceRecord, filename: str | None
) -> tuple[str, Path, str, int]:
    """Descarga ``url`` a un temporal y devuelve (nombre, temporal, sha256, bytes).

    Reintenta hasta ``MAX_RETRIES`` veces si el servidor responde 429 o 503.
    """
    for attempt in range(MAX_RETRIES + 1):
        try:
            return _download_once(http, url, raw_dir, source, filename)
        except _RetryableError as exc:
            if attempt == MAX_RETRIES:
                status = exc.response.status_code
                raise FetchError(
                    f"No se pudo descargar {url}: {status} tras {MAX_RETRIES} reintentos"
                ) from exc
            time.sleep(_retry_wait(exc.response, attempt))
    raise AssertionError("inalcanzable")


def _download_once(
    http: httpx.Client, url: str, raw_dir: Path, source: SourceRecord, filename: str | None
) -> tuple[str, Path, str, int]:
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=raw_dir, delete=False, suffix=".part") as tmp:
        tmp_path = Path(tmp.name)
        try:
            with http.stream("GET", url) as response:
                if response.status_code in RETRY_STATUS:
                    raise _RetryableError(response)
                response.raise_for_status()
                name = filename or _filename(source, response)
                for block in response.iter_bytes():
                    tmp.write(block)
                    digest.update(block)
                    size += len(block)
        except _RetryableError:
            tmp.close()
            tmp_path.unlink(missing_ok=True)
            raise
        except httpx.HTTPError as exc:
            tmp.close()
            tmp_path.unlink(missing_ok=True)
            raise FetchError(f"No se pudo descargar {url}: {exc}") from exc
    return name, tmp_path, digest.hexdigest(), size


def _store(
    settings: Settings,
    source: SourceRecord,
    raw_dir: Path,
    url: str,
    downloaded: tuple[str, Path, str, int],
    force: bool,
) -> FetchResult:
    """Mueve el temporal a su sitio y actualiza ``_meta.yaml``."""
    name, tmp_path, sha, size = downloaded
    target = raw_dir / name
    previous = read_meta(raw_dir)
    previous_file = next((f for f in previous.files if f.name == name), None) if previous else None
    if target.exists() and previous_file and previous_file.sha256 == sha:
        tmp_path.unlink()
        return FetchResult(source.id, target, sha, size, changed=False)
    if target.exists() and not force:
        tmp_path.unlink()
        raise FetchError(f"{target} ha cambiado respecto a la descarga anterior; usa --force")
    tmp_path.replace(target)

    warnings = []
    if size > MAX_VERSIONED_BYTES:
        relpath = target.relative_to(settings.root).as_posix()
        _ignore_large_file(settings.root, relpath)
        warnings.append(f"{relpath} supera 20 MB: no se versiona (añadido a .gitignore)")
    files = [f for f in (previous.files if previous else []) if f.name != name]
    files.append(RawFile(name=name, url=url, sha256=sha, bytes=size))
    write_meta(
        raw_dir,
        RawFileMeta(
            source_id=source.id,
            url=source.url,
            downloaded_at=datetime.now(UTC),
            files=files,
        ),
    )
    return FetchResult(source.id, target, sha, size, changed=True, warnings=warnings)


def fetch_source(
    source_id: str,
    settings: Settings,
    *,
    force: bool = False,
    refresh: bool = False,
    client: httpx.Client | None = None,
) -> list[FetchResult]:
    """Descarga los archivos de ``source_id`` (solo ``origin: download``).

    Si la fuente tiene ``downloads``, baja cada uno con su nombre; si no, baja ``url``.
    Los ``downloads`` ya bajados desde la misma URL (según ``_meta.yaml``) se saltan sin
    pedirlos de nuevo, salvo con ``refresh`` o ``force``, que los vuelven a comprobar.
    """
    source = get_source(source_id, settings.root)
    if source.origin != SourceOrigin.download:
        raise FetchError(
            f"«{source_id}» tiene origin: {source.origin}; cópiala a mano a "
            f"data/raw/{source_id}/ con su {RAW_META_FILENAME}"
        )
    targets = [(d.url, d.filename) for d in source.downloads] or [(source.url, None)]
    raw_dir = settings.paths.raw / source.id
    raw_dir.mkdir(parents=True, exist_ok=True)
    own_client = client is None
    http = client or httpx.Client(
        follow_redirects=True,
        timeout=settings.llm.timeout_s * 5,
        headers={"User-Agent": USER_AGENT},
    )
    meta = read_meta(raw_dir)
    known = {(f.name, f.url): f for f in meta.files} if meta and not (refresh or force) else {}
    results = []
    requested = False
    try:
        for url, filename in targets:
            previous = known.get((filename, url))
            if previous and (raw_dir / previous.name).is_file():
                results.append(
                    FetchResult(
                        source.id,
                        raw_dir / previous.name,
                        previous.sha256,
                        previous.bytes,
                        changed=False,
                        skipped=True,
                    )
                )
                continue
            if requested:
                time.sleep(DOWNLOAD_PAUSE_S)
            requested = True
            downloaded = _download(http, url, raw_dir, source, filename)
            results.append(_store(settings, source, raw_dir, url, downloaded, force))
    finally:
        if own_client:
            http.close()
    return results


def import_files(
    source_id: str, settings: Settings, files: list[Path], *, force: bool = False
) -> list[FetchResult]:
    """Copia a ``data/raw/<id>/`` archivos descargados a mano (``origin: manual``).

    Registra en ``_meta.yaml`` la URL de la fuente, la fecha de importación y la huella.
    """
    source = get_source(source_id, settings.root)
    if source.origin != SourceOrigin.manual:
        raise FetchError(f"«{source_id}» tiene origin: {source.origin}; usa memoria fetch")
    raw_dir = settings.paths.raw / source.id
    raw_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for path in files:
        if not path.is_file():
            raise FetchError(f"No existe el archivo {path}")
        digest = hashlib.sha256()
        with (
            path.open("rb") as src,
            tempfile.NamedTemporaryFile(dir=raw_dir, delete=False, suffix=".part") as tmp,
        ):
            for block in iter(lambda: src.read(1 << 20), b""):
                tmp.write(block)
                digest.update(block)
        downloaded = (path.name, Path(tmp.name), digest.hexdigest(), path.stat().st_size)
        results.append(_store(settings, source, raw_dir, source.url, downloaded, force))
    return results
