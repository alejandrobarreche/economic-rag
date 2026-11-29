"""Descarga de fuentes (``memoria fetch``) a ``data/raw/<id>/`` con ``_meta.yaml``."""

from __future__ import annotations

import hashlib
import re
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
import yaml

from memoria.config import Settings, get_source
from memoria.constants import MAX_VERSIONED_BYTES, RAW_META_FILENAME
from memoria.contracts import RawFile, RawFileMeta, SourceOrigin, SourceRecord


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


def fetch_source(
    source_id: str,
    settings: Settings,
    *,
    force: bool = False,
    client: httpx.Client | None = None,
) -> FetchResult:
    """Descarga la fuente ``source_id`` (solo ``origin: download``)."""
    source = get_source(source_id, settings.root)
    if source.origin != SourceOrigin.download or not source.url:
        raise FetchError(
            f"«{source_id}» tiene origin: {source.origin}; cópiala a mano a "
            f"data/raw/{source_id}/ con su {RAW_META_FILENAME}"
        )
    raw_dir = settings.paths.raw / source.id
    raw_dir.mkdir(parents=True, exist_ok=True)
    own_client = client is None
    http = client or httpx.Client(follow_redirects=True, timeout=settings.llm.timeout_s * 5)
    digest = hashlib.sha256()
    size = 0
    try:
        with (
            http.stream("GET", source.url) as response,
            tempfile.NamedTemporaryFile(dir=raw_dir, delete=False, suffix=".part") as tmp,
        ):
            response.raise_for_status()
            name = _filename(source, response)
            for block in response.iter_bytes():
                tmp.write(block)
                digest.update(block)
                size += len(block)
            tmp_path = Path(tmp.name)
    except httpx.HTTPError as exc:
        raise FetchError(f"No se pudo descargar {source.url}: {exc}") from exc
    finally:
        if own_client:
            http.close()

    sha = digest.hexdigest()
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
    files.append(RawFile(name=name, sha256=sha, bytes=size))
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
