"""Informe de calidad: qué hay en cada etapa del flujo y qué parece estar mal.

Etapas: bandeja → fuentes → textos ingeridos → datos ingeridos → fragmentos → índice →
evaluación. Cada comprobación es heurística: señala candidatos a revisar, no demuestra que
algo esté bien. Lo que no se puede comprobar solo (que el texto de una página sea fiel al
original) se mide con la revisión manual de páginas (``quality/reviews.py``).
"""

from __future__ import annotations

import csv
import hashlib
import itertools
import json
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from memoria.config import (
    Settings,
    index_dir,
    index_hash,
    load_catalog,
    load_sources,
)
from memoria.contracts import (
    Chunk,
    ChunkKind,
    DataRow,
    Document,
    ExtractionMethod,
    InboxFile,
    Metric,
    QualityCheck,
    QualityReport,
    Severity,
    SourceKind,
    SourceProgress,
    SourceRecord,
    SourceStatus,
    Stage,
)
from memoria.quality.marks import read_marks, summarize_marks
from memoria.quality.reviews import read_reviews, summarize

MAX_EXAMPLES = 20
EMPTY_PAGE_CHARS = 40
LOW_DENSITY_CHARS_PER_PAGE = 500
SHORT_CHUNK_CHARS = 120
LOW_LETTER_RATIO = 0.4
CHARS_PER_TOKEN = 3.0
OUTLIER_Z = 10.0
OUTLIER_MIN_POINTS = 8
SCALE_JUMP = 10.0
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TOC_RE = re.compile(r"(?:\.\s?){6,}\s*\d+")
REPLACEMENT = "�"

_SHA_CACHE: dict[tuple[str, int, float], str] = {}


@dataclass
class Snapshot:
    """Todo lo que lee el informe, cargado una vez."""

    sources: list[SourceRecord]
    documents: list[Document]
    observations: list[tuple] | None  # filas del almacén o None si no existe
    observations_error: str | None
    chunks: list[Chunk] | None
    manifest: dict | None
    raw_files: dict[str, list[Path]] = field(default_factory=dict)


# ── utilidades ──────────────────────────────────────────────────────────────


def file_sha256(path: Path) -> str:
    """sha256 de un archivo, con caché por ruta, tamaño y fecha de modificación."""
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime)
    if key not in _SHA_CACHE:
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
        _SHA_CACHE[key] = digest.hexdigest()
    return _SHA_CACHE[key]


def _files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        p
        for p in folder.rglob("*")
        if p.is_file() and not p.name.startswith(".") and p.name != "_meta.yaml"
    )


def _check(
    stage: str,
    check_id: str,
    title: str,
    bad: list[str],
    *,
    fail: Severity = Severity.warn,
    ok_message: str,
    bad_message: str,
    how_to_fix: str = "",
) -> QualityCheck:
    """Comprobación que falla (con ``fail``) si ``bad`` no está vacía."""
    return QualityCheck(
        id=check_id,
        stage=stage,
        title=title,
        severity=fail if bad else Severity.ok,
        count=len(bad),
        message=bad_message.format(n=len(bad)) if bad else ok_message,
        how_to_fix=how_to_fix if bad else "",
        examples=bad[:MAX_EXAMPLES],
    )


def _pct(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _label(doc: Document, page: int | None = None) -> str:
    where = f" p. {page}" if page is not None else ""
    return f"{doc.source_id} · {doc.title[:60]}{where}"


# ── carga ──────────────────────────────────────────────────────────────────


def load_snapshot(settings: Settings) -> Snapshot:
    """Lee fuentes, data/raw, documentos, almacén e índice actuales."""
    from memoria.indexing.run import CHUNKS_FILE, MANIFEST_FILE, read_chunks
    from memoria.ingest.run import documents_path, read_documents

    sources = load_sources(settings.root)
    documents = [
        doc
        for s in sources
        if documents_path(settings, s.id).exists()
        for doc in read_documents(documents_path(settings, s.id))
    ]
    observations, error = None, None
    if settings.paths.warehouse.exists():
        try:
            from memoria.data.store import connect

            con = connect(settings)
            try:
                observations = con.execute(
                    "SELECT source_id, series_code, indicator_id, territory, period, year, value, "
                    "unit, price_basis, base_year FROM observations"
                ).fetchall()
            finally:
                con.close()
        except Exception as exc:  # almacén bloqueado por una ingesta en marcha, etc.
            error = str(exc)
    target = index_dir(settings)
    chunks = read_chunks(target / CHUNKS_FILE) if (target / CHUNKS_FILE).exists() else None
    manifest_path = target / MANIFEST_FILE
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else None
    raw_files = {s.id: _files(settings.paths.raw / s.id) for s in sources}
    return Snapshot(sources, documents, observations, error, chunks, manifest, raw_files)


# ── etapas ─────────────────────────────────────────────────────────────────


def inbox_stage(settings: Settings, snap: Snapshot) -> tuple[Stage, list[InboxFile]]:
    known: dict[str, str] = {}
    for source_id, files in snap.raw_files.items():
        for path in files:
            known[file_sha256(path)] = source_id
    inbox = [
        InboxFile(
            name=str(p.relative_to(settings.paths.inbox)),
            bytes=p.stat().st_size,
            registered_as=known.get(file_sha256(p)),
        )
        for p in _files(settings.paths.inbox)
    ]
    pending = [f.name for f in inbox if f.registered_as is None]
    stage = Stage(
        id="inbox",
        title="Bandeja",
        metrics=[
            Metric(label="Archivos", value=len(inbox)),
            Metric(label="Ya registrados", value=len(inbox) - len(pending)),
            Metric(label="Pendientes", value=len(pending), hint="sin copia en data/raw"),
        ],
        checks=[
            _check(
                "inbox",
                "inbox_pending",
                "Archivos de la bandeja sin registrar",
                pending,
                fail=Severity.info,
                ok_message="Todo lo de la bandeja está ya en data/raw.",
                bad_message="{n} archivos esperan su entrada en sources.yaml.",
                how_to_fix="Añade la fuente a config/sources.yaml y ejecuta "
                "`memoria import --source <id> bandeja/<archivo>`.",
            )
        ],
    )
    return stage, inbox


def sources_stage(settings: Settings, snap: Snapshot) -> Stage:
    from memoria.ingest.fetch import read_meta

    active = [s for s in snap.sources if s.status == SourceStatus.active]
    no_raw = [s.id for s in active if not snap.raw_files[s.id]]
    no_meta, bad_sha = [], []
    for s in snap.sources:
        if not snap.raw_files[s.id]:
            continue
        meta = read_meta(settings.paths.raw / s.id)
        if meta is None:
            no_meta.append(s.id)
            continue
        for f in meta.files:
            path = settings.paths.raw / s.id / f.name
            if path.exists() and file_sha256(path) != f.sha256:
                bad_sha.append(f"{s.id}/{f.name}")
    doc_sources = {d.source_id for d in snap.documents}
    obs_sources = {r[0] for r in snap.observations or []}
    not_ingested = [
        s.id
        for s in active
        if snap.raw_files[s.id]
        and s.kind != SourceKind.reference
        and s.id not in doc_sources
        and s.id not in obs_sources
    ]
    candidates = [s.id for s in snap.sources if s.status == SourceStatus.candidate]
    kinds = Counter(s.kind.value for s in active)
    return Stage(
        id="sources",
        title="Fuentes",
        metrics=[
            Metric(label="En sources.yaml", value=len(snap.sources)),
            Metric(label="Activas", value=len(active)),
            Metric(label="Textos / datos", value=f"{kinds['document']} / {kinds['dataset']}"),
            Metric(label="Candidatas", value=len(candidates), hint="no se ingieren"),
            Metric(label="Con archivos", value=sum(1 for s in active if snap.raw_files[s.id])),
        ],
        checks=[
            _check(
                "sources",
                "active_without_raw",
                "Fuentes activas sin archivos",
                no_raw,
                fail=Severity.error,
                ok_message="Todas las fuentes activas están descargadas.",
                bad_message="{n} fuentes activas no tienen archivos en data/raw.",
                how_to_fix="`memoria fetch --source <id>` o `memoria import` si es manual.",
            ),
            _check(
                "sources",
                "missing_meta",
                "Archivos sin _meta.yaml",
                no_meta,
                fail=Severity.error,
                ok_message="Cada carpeta de data/raw tiene su _meta.yaml.",
                bad_message="{n} carpetas sin _meta.yaml: no se sabe de dónde salen.",
                how_to_fix="Vuelve a traerlas con `memoria fetch` o `memoria import`.",
            ),
            _check(
                "sources",
                "checksum_mismatch",
                "Archivos modificados",
                bad_sha,
                fail=Severity.error,
                ok_message="Los archivos coinciden con la huella sha256 de su descarga.",
                bad_message="{n} archivos no coinciden con su huella: se han modificado.",
                how_to_fix="data/raw es de solo lectura: vuelve a descargarlos.",
            ),
            _check(
                "sources",
                "downloaded_not_ingested",
                "Descargadas sin ingerir",
                not_ingested,
                ok_message="Todo lo descargado está ingerido.",
                bad_message="{n} fuentes descargadas no se han ingerido.",
                how_to_fix="`memoria ingest --source <id>`.",
            ),
            _check(
                "sources",
                "candidates",
                "Fuentes candidatas",
                candidates,
                fail=Severity.info,
                ok_message="No hay fuentes candidatas pendientes.",
                bad_message="{n} fuentes candidatas: no entran hasta pasar a active.",
            ),
        ],
    )


def documents_stage(snap: Snapshot, catalog_episodes: set[str]) -> Stage:
    docs = snap.documents
    empty, ocr_docs, residual, no_episode, no_period, low_density = [], [], [], [], [], []
    control: list[str] = []
    pages = ocr = repaired = 0
    for d in docs:
        pages += len(d.page_spans)
        repaired += len(d.text_repairs)
        n_ocr = sum(1 for s in d.page_spans if s.extraction == ExtractionMethod.ocr)
        ocr += n_ocr
        if n_ocr:
            ocr_docs.append(f"{_label(d)}: {n_ocr} págs. con OCR")
        for s in d.page_spans:
            text = d.text_md[s.char_start : s.char_end]
            if sum(1 for c in text if not c.isspace()) < EMPTY_PAGE_CHARS:
                empty.append(_label(d, s.page))
        if (n := d.text_md.count(REPLACEMENT)) > 0:
            residual.append(f"{_label(d)}: {n} «{REPLACEMENT}»")
        if (n := len(CONTROL_RE.findall(d.text_md))) > 0:
            control.append(f"{_label(d)}: {n} caracteres de control")
        if not d.episodes or not set(d.episodes) <= catalog_episodes:
            no_episode.append(_label(d))
        if not d.period:
            no_period.append(_label(d))
        if d.page_spans and len(d.text_md) / len(d.page_spans) < LOW_DENSITY_CHARS_PER_PAGE:
            low_density.append(f"{_label(d)}: {len(d.text_md) // len(d.page_spans)} car./pág.")
    return Stage(
        id="documents",
        title="Textos ingeridos",
        metrics=[
            Metric(label="Documentos", value=len(docs)),
            Metric(label="Páginas", value=pages),
            Metric(label="Caracteres", value=sum(len(d.text_md) for d in docs)),
            Metric(label="Páginas con OCR", value=ocr),
            Metric(label="«�» reparados", value=repaired),
        ],
        checks=[
            _check(
                "documents",
                "empty_pages",
                "Páginas casi vacías",
                empty,
                ok_message="Ninguna página ha salido vacía.",
                bad_message="{n} páginas con menos de 40 caracteres: en blanco, solo imagen "
                "o fallo de extracción.",
                how_to_fix="Ábrelas en «Revisar páginas»; si el original tiene texto, falla "
                "la extracción.",
            ),
            _check(
                "documents",
                "ocr_pages",
                "Documentos con páginas leídas por OCR",
                ocr_docs,
                fail=Severity.info,
                ok_message="Ninguna página ha necesitado OCR.",
                bad_message="{n} documentos tienen páginas escaneadas: revisa una muestra.",
            ),
            _check(
                "documents",
                "residual_replacement",
                "Caracteres «�» sin reparar",
                residual,
                ok_message="No queda ningún «�».",
                bad_message="{n} documentos aún tienen «�».",
                how_to_fix="`memoria repair --source <id>`.",
            ),
            _check(
                "documents",
                "control_chars",
                "Caracteres de control invisibles",
                control,
                ok_message="El texto no contiene caracteres de control.",
                bad_message="{n} documentos con caracteres de control (p. ej. \\x07): "
                "restos de la maquetación del PDF.",
                how_to_fix="Se pueden quitar al ingerir; no afectan a la búsqueda, sí a las citas.",
            ),
            _check(
                "documents",
                "missing_episodes",
                "Documentos sin episodio válido",
                no_episode,
                ok_message="Todos los documentos tienen episodio del catálogo.",
                bad_message="{n} documentos sin episodio: los filtros no los encontrarán.",
                how_to_fix="Añade `episodes` a la descarga en config/sources.yaml.",
            ),
            _check(
                "documents",
                "missing_period",
                "Documentos sin periodo",
                no_period,
                ok_message="Todos los documentos tienen periodo.",
                bad_message="{n} documentos sin periodo.",
                how_to_fix="Añade `period` a la descarga en config/sources.yaml.",
            ),
            _check(
                "documents",
                "low_density",
                "Poco texto por página",
                low_density,
                ok_message="Todos los PDF tienen una densidad de texto normal.",
                bad_message="{n} documentos con menos de 500 caracteres por página.",
                how_to_fix="Puede ser un PDF de gráficos o una extracción fallida: revísalo.",
            ),
        ],
    )


def observations_stage(settings: Settings, snap: Snapshot, indicator_ids: set[str]) -> Stage:
    from memoria.data.queries import detect_conflicts

    if snap.observations is None:
        return Stage(
            id="observations",
            title="Datos ingeridos",
            checks=[
                QualityCheck(
                    id="no_warehouse",
                    stage="observations",
                    title="Almacén de datos",
                    severity=Severity.error,
                    message=snap.observations_error or "No existe data/warehouse.duckdb.",
                    how_to_fix="`memoria ingest` (y cierra otros procesos que lo usen).",
                )
            ],
        )
    rows = snap.observations
    this_year = date.today().year
    future = [f"{r[0]} · {r[2]} · {r[3]} · {r[4]}" for r in rows if r[5] >= this_year]
    keys = Counter((r[0], r[1], r[3], r[4]) for r in rows)
    dups = [f"{k[0]} · {k[1]} · {k[2]} · {k[3]} ({n} veces)" for k, n in keys.items() if n > 1]
    series: dict[tuple, list[tuple]] = defaultdict(list)
    for r in rows:
        series[(r[0], r[2], r[3], r[7])].append(r)
    scored, jumps = [], []
    for (src, ind, ter, unit), pts in series.items():
        pts = sorted(pts, key=lambda p: p[5])
        if "%" not in unit:  # niveles: un salto de ×10 entre años seguidos huele a escala
            for a, b in itertools.pairwise(pts):
                if b[5] == a[5] + 1 and a[6] > 0 and b[6] > 0:
                    ratio = b[6] / a[6]
                    if ratio >= SCALE_JUMP or ratio <= 1 / SCALE_JUMP:
                        jumps.append(
                            f"{src} · {ind} · {ter}: {a[4]} {a[6]:g} → {b[4]} {b[6]:g} ({unit})"
                        )
        if len(pts) < OUTLIER_MIN_POINTS:
            continue
        values = [p[6] for p in pts]
        med = statistics.median(values)
        mad = statistics.median(abs(v - med) for v in values) * 1.4826
        if not mad:
            continue
        for p in pts:
            z = abs(p[6] - med) / mad
            if z > OUTLIER_Z:
                scored.append((z, f"{src} · {ind} · {ter} · {p[4]}: {p[6]:g} (mediana {med:g})"))
    outliers = [text for _, text in sorted(scored, reverse=True)]
    data_rows = [
        DataRow(
            indicator_id=r[2],
            territory=r[3],
            period=r[4],
            value=r[6],
            unit=r[7],
            price_basis=r[8],
            base_year=r[9],
            source_id=r[0],
        )
        for r in rows
    ]
    conflicts = detect_conflicts(data_rows, settings.retrieval.conflicts.rel_tolerance)
    by_pair = Counter(
        (c.indicator_id, " / ".join(sorted(v.source_id for v in c.values))) for c in conflicts
    )
    conflict_lines = [f"{ind} · {pair}: {n} periodos" for (ind, pair), n in by_pair.most_common()]
    present = {r[2] for r in rows}
    missing_ind = sorted(indicator_ids - present)
    years = [r[5] for r in rows]
    return Stage(
        id="observations",
        title="Datos ingeridos",
        metrics=[
            Metric(label="Observaciones", value=len(rows)),
            Metric(label="Series", value=len(series), hint="fuente × indicador × territorio"),
            Metric(label="Indicadores", value=f"{len(present)} de {len(indicator_ids)}"),
            Metric(label="Territorios", value=len({r[3] for r in rows})),
            Metric(label="Años", value=f"{min(years)}–{max(years)}" if years else "—"),
        ],
        checks=[
            _check(
                "observations",
                "future_years",
                "Años sin cerrar o proyecciones",
                future,
                fail=Severity.error,
                ok_message=f"No hay datos de {this_year} en adelante.",
                bad_message="{n} observaciones de este año o posteriores: probables proyecciones.",
                how_to_fix="Ajusta `max_year` o `last_actual_column` en tabular_mapping.",
            ),
            _check(
                "observations",
                "duplicates",
                "Observaciones repetidas",
                dups,
                fail=Severity.error,
                ok_message="Ninguna serie repite periodo.",
                bad_message="{n} combinaciones fuente × serie × territorio × periodo repetidas.",
                how_to_fix="Revisa el tabular_mapping de esa fuente.",
            ),
            _check(
                "observations",
                "scale_jumps",
                "Saltos de escala",
                jumps,
                ok_message="Ninguna serie de niveles se multiplica o divide por 10 de un año "
                "al siguiente.",
                bad_message="{n} saltos de ×10 entre años seguidos: posible cambio de unidad "
                "(miles/millones) o de moneda.",
                how_to_fix="Revisa `scale` y la unidad en el tabular_mapping de la fuente.",
            ),
            _check(
                "observations",
                "outliers",
                "Valores extremos",
                outliers,
                fail=Severity.info,
                ok_message="Ningún valor se aleja de forma anómala de su serie.",
                bad_message="{n} valores a más de 10 desviaciones robustas de la mediana "
                "de su serie.",
                how_to_fix="Compáralo con la fuente: puede ser real (hiperinflación) o un "
                "error de escala o unidad.",
            ),
            _check(
                "observations",
                "conflicts",
                "Discrepancias entre fuentes",
                conflict_lines,
                fail=Severity.info,
                ok_message="Las fuentes coinciden donde se solapan.",
                bad_message=f"{len(conflicts)} periodos con fuentes que difieren más de un "
                f"{settings.retrieval.conflicts.rel_tolerance:.0%}; se muestran ambas.",
            ),
            _check(
                "observations",
                "missing_indicators",
                "Indicadores del catálogo sin datos",
                missing_ind,
                ok_message="Todos los indicadores tienen datos.",
                bad_message="{n} indicadores del catálogo no tienen ninguna observación.",
            ),
        ],
    )


def chunks_stage(snap: Snapshot, settings: Settings) -> Stage:
    if snap.chunks is None:
        return Stage(
            id="chunks",
            title="Fragmentos",
            checks=[
                QualityCheck(
                    id="no_chunks",
                    stage="chunks",
                    title="Fragmentos del índice actual",
                    severity=Severity.error,
                    message="No hay índice para la configuración actual.",
                    how_to_fix="`memoria index`.",
                )
            ],
        )
    chunks = snap.chunks
    sizes = [c.char_count for c in chunks]
    max_tokens = settings.indexing.embeddings.max_seq_length

    def lab(c: Chunk) -> str:
        page = f" p. {c.page_start}" if c.page_start is not None else ""
        return f"{c.chunk_id}{page}: {c.text[:70]!r}"

    short = [lab(c) for c in chunks if c.char_count < SHORT_CHUNK_CHARS]
    low_letters = [
        lab(c)
        for c in chunks
        if c.kind == ChunkKind.text
        and sum(ch.isalpha() for ch in c.text) / max(1, len(c.text)) < LOW_LETTER_RATIO
    ]
    toc = [lab(c) for c in chunks if len(TOC_RE.findall(c.text)) >= 3]
    seen: dict[str, str] = {}
    dups = []
    for c in chunks:
        key = re.sub(r"\s+", " ", c.text).strip().lower()
        if key in seen:
            dups.append(f"{c.chunk_id} = {seen[key]}: {c.text[:60]!r}")
        else:
            seen[key] = c.chunk_id
    too_long = (
        [lab(c) for c in chunks if len(c.embed_text or c.text) / CHARS_PER_TOKEN > max_tokens]
        if max_tokens
        else []
    )
    replacement = [lab(c) for c in chunks if REPLACEMENT in c.text]
    pdf_docs = {d.doc_id for d in snap.documents if d.page_spans}
    no_page = [lab(c) for c in chunks if c.doc_id in pdf_docs and c.page_start is None]
    chunked = {c.doc_id for c in chunks}
    no_chunks = [_label(d) for d in snap.documents if d.doc_id not in chunked]
    kinds = Counter(c.kind.value for c in chunks)
    return Stage(
        id="chunks",
        title="Fragmentos",
        metrics=[
            Metric(label="Fragmentos", value=len(chunks)),
            Metric(label="Texto / tablas", value=f"{kinds['text']} / {kinds['table']}"),
            Metric(
                label="Mediana",
                value=int(statistics.median(sizes)) if sizes else 0,
                hint="caracteres",
            ),
            Metric(label="P10 – P90", value=f"{_pct(sizes, 0.1)} – {_pct(sizes, 0.9)}"),
            Metric(label="Con años citados", value=sum(1 for c in chunks if c.years_mentioned)),
        ],
        checks=[
            _check(
                "chunks",
                "docs_without_chunks",
                "Documentos sin fragmentos",
                no_chunks,
                fail=Severity.error,
                ok_message="Todos los documentos están fragmentados.",
                bad_message="{n} documentos ingeridos no están en el índice.",
                how_to_fix="`memoria index`.",
            ),
            _check(
                "chunks",
                "short_chunks",
                "Fragmentos muy cortos",
                short,
                ok_message="Ningún fragmento baja de 120 caracteres.",
                bad_message="{n} fragmentos de menos de 120 caracteres: notas al pie, "
                "títulos sueltos…",
                how_to_fix="Se pueden filtrar o unir al anterior (Fase 4).",
            ),
            _check(
                "chunks",
                "low_letters",
                "Fragmentos con pocas letras",
                low_letters,
                fail=Severity.info,
                ok_message="Los fragmentos de texto tienen texto.",
                bad_message="{n} fragmentos de texto con menos de un 40 % de letras: cifras "
                "sueltas o tablas mal detectadas.",
            ),
            _check(
                "chunks",
                "table_of_contents",
                "Índices y sumarios",
                toc,
                fail=Severity.info,
                ok_message="No se detectan páginas de índice.",
                bad_message="{n} fragmentos parecen un índice («Capítulo …… 12»).",
            ),
            _check(
                "chunks",
                "duplicates",
                "Fragmentos repetidos",
                dups,
                ok_message="No hay dos fragmentos con el mismo texto.",
                bad_message="{n} fragmentos repiten el texto de otro.",
            ),
            _check(
                "chunks",
                "over_token_limit",
                "Fragmentos que el modelo recorta",
                too_long,
                ok_message=f"Todos caben en los {max_tokens} tokens del modelo.",
                bad_message=f"{{n}} fragmentos pasan de unos {max_tokens} tokens: el final no "
                "se tiene en cuenta en la búsqueda densa.",
                how_to_fix="Baja table_max_chars o sube max_seq_length.",
            ),
            _check(
                "chunks",
                "replacement_chars",
                "Fragmentos con «�»",
                replacement,
                ok_message="Ningún fragmento contiene «�».",
                bad_message="{n} fragmentos contienen «�».",
            ),
            _check(
                "chunks",
                "missing_pages",
                "Fragmentos de PDF sin página",
                no_page,
                ok_message="Todos los fragmentos de PDF saben su página.",
                bad_message="{n} fragmentos de PDF sin página: no se podrán citar bien.",
            ),
        ],
    )


def index_stage(settings: Settings, snap: Snapshot) -> Stage:
    from memoria.indexing.run import interim_fingerprint

    target = index_dir(settings)
    if snap.manifest is None:
        return Stage(
            id="index",
            title="Índice",
            checks=[
                QualityCheck(
                    id="no_index",
                    stage="index",
                    title="Índice de la configuración actual",
                    severity=Severity.error,
                    message=f"No existe {target.name}.",
                    how_to_fix="`memoria index`.",
                )
            ],
        )
    stale = snap.manifest.get("interim") != interim_fingerprint(settings)
    size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    others = [p.name for p in settings.paths.index_root.iterdir() if p.is_dir() and p != target]
    return Stage(
        id="index",
        title="Índice",
        metrics=[
            Metric(label="Hash", value=index_hash(settings)),
            Metric(label="Modelo", value=settings.indexing.embeddings.model),
            Metric(label="Fragmentos", value=snap.manifest.get("n_chunks", 0)),
            Metric(label="Tamaño", value=f"{size / 1e6:.0f} MB"),
            Metric(label="Creado", value=str(snap.manifest.get("created_at", ""))[:16]),
        ],
        checks=[
            QualityCheck(
                id="stale_index",
                stage="index",
                title="Índice al día",
                severity=Severity.warn if stale else Severity.ok,
                count=int(stale),
                message="Los textos ingeridos han cambiado desde que se creó el índice."
                if stale
                else "El índice corresponde a los textos ingeridos actuales.",
                how_to_fix="`memoria index`." if stale else "",
            ),
            _check(
                "index",
                "other_indexes",
                "Otros índices guardados",
                others,
                fail=Severity.info,
                ok_message="Solo existe el índice actual.",
                bad_message="{n} índices de otras configuraciones (sirven para comparar).",
            ),
        ],
    )


def eval_stage(settings: Settings) -> Stage:
    path = settings.paths.eval / "experiments.csv"
    runs = list(csv.DictReader(path.open(encoding="utf-8"))) if path.exists() else []
    metrics = [Metric(label="Ejecuciones", value=len(runs))]
    if runs:
        last = runs[-1]
        for key, label in (
            ("retrieval_hit", "Fuente esperada encontrada"),
            ("status_accuracy", "Estado correcto"),
            ("citation_validity", "Citas válidas"),
            ("final_citation_validity", "Citas válidas en la respuesta final"),
        ):
            if last.get(key):
                metrics.append(Metric(label=label, value=f"{float(last[key]):.0%}"))
        metrics.append(Metric(label="Última", value=last.get("timestamp", "")[:16]))
    return Stage(
        id="eval",
        title="Evaluación",
        metrics=metrics,
        checks=[
            QualityCheck(
                id="eval_runs",
                stage="eval",
                title="Banco de preguntas ejecutado",
                severity=Severity.ok if runs else Severity.info,
                count=len(runs),
                message=f"Última ejecución el {runs[-1].get('timestamp', '')[:10]}."
                if runs
                else "Aún no se ha pasado el banco: no hay medida de recuperación.",
                how_to_fix="" if runs else "`memoria eval`.",
            )
        ],
    )


def source_progress(snap: Snapshot, stages: list[Stage]) -> list[SourceProgress]:
    docs_by = defaultdict(list)
    for d in snap.documents:
        docs_by[d.source_id].append(d)
    obs_by = defaultdict(list)
    for r in snap.observations or []:
        obs_by[r[0]].append(r)
    chunks_by = Counter(c.source_id for c in snap.chunks or [])
    issue_text = [
        ex
        for st in stages
        for c in st.checks
        if c.severity in (Severity.warn, Severity.error)
        for ex in c.examples
    ]
    out = []
    for s in snap.sources:
        docs, obs, files = docs_by[s.id], obs_by[s.id], snap.raw_files[s.id]
        years = [r[5] for r in obs] or [y for d in docs if d.period for y in d.period]
        out.append(
            SourceProgress(
                source_id=s.id,
                title=s.title,
                kind=s.kind.value,
                format=s.format.value,
                status=s.status.value,
                files=len(files),
                raw_bytes=sum(p.stat().st_size for p in files),
                documents=len(docs),
                pages=sum(len(d.page_spans) for d in docs),
                ocr_pages=sum(
                    1 for d in docs for sp in d.page_spans if sp.extraction == ExtractionMethod.ocr
                ),
                observations=len(obs),
                indicators=len({r[2] for r in obs}),
                territories=len({r[3] for r in obs}),
                years=(min(years), max(years)) if years else None,
                chunks=chunks_by[s.id],
                issues=sum(1 for ex in issue_text if ex.startswith(s.id)),
            )
        )
    return out


def build_report(settings: Settings, snap: Snapshot | None = None) -> QualityReport:
    """Informe de calidad de todo el proyecto."""
    snap = snap or load_snapshot(settings)
    catalog = load_catalog(settings.root)
    inbox, inbox_files = inbox_stage(settings, snap)
    stages = [
        inbox,
        sources_stage(settings, snap),
        documents_stage(snap, {e.id for e in catalog.episodes}),
        observations_stage(settings, snap, {i.id for i in catalog.indicators}),
        chunks_stage(snap, settings),
        index_stage(settings, snap),
        eval_stage(settings),
    ]
    text_docs = [d for d in snap.documents if d.page_spans]
    return QualityReport(
        generated_at=datetime.now(UTC),
        index_hash=index_hash(settings),
        stages=stages,
        sources=source_progress(snap, stages),
        inbox=inbox_files,
        reviews=summarize(read_reviews(settings), text_docs),
        marks=summarize_marks(read_marks(settings)),
    )
