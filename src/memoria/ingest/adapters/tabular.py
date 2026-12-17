"""Adaptador tabular: CSV, Excel y JSON en formato largo, con años o con indicadores en columnas."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import ClassVar

import pandas as pd

from memoria import registry
from memoria.contracts import (
    Aggregation,
    Catalog,
    IndicatorDef,
    Measure,
    Observation,
    PriceBasis,
    SourceFormat,
    SourceRecord,
    TabularLayout,
    TabularMapping,
    normalize_text,
    parse_period,
)
from memoria.contracts.sources import OPTIONAL_COLUMNS
from memoria.ingest.adapters.base import AdapterError, AdapterOutput, BaseAdapter

YEAR_COLUMN_RE = re.compile(r"^\s*(\d{4})(?:\.0)?\s*$")


def read_table(path: Path, source_format: SourceFormat, mapping: TabularMapping) -> pd.DataFrame:
    """Lee la tabla original como texto (los valores se convierten después)."""
    if source_format == SourceFormat.csv:
        return pd.read_csv(path, skiprows=mapping.skip_rows, dtype=str, keep_default_na=False)
    if source_format == SourceFormat.xlsx:
        return pd.read_excel(
            path,
            sheet_name=mapping.sheet if mapping.sheet is not None else 0,
            skiprows=mapping.skip_rows,
            dtype=str,
            keep_default_na=False,
        )
    if source_format == SourceFormat.json:
        records = json_records(json.loads(path.read_text(encoding="utf-8")))
        if records is None:
            raise AdapterError(f"{path.name}: se esperaba una lista de registros")
        frame = pd.json_normalize(records).iloc[mapping.skip_rows :]
        return frame.astype(str)
    raise AdapterError(f"Formato tabular no admitido: {source_format}")


def json_records(content: object) -> list[dict] | None:
    """Lista de registros de un JSON.

    Admite una lista de registros, ``{"data": [...]}`` y la forma de la API del Banco
    Mundial, ``[metadatos, [registros]]``. Los campos anidados se aplanan después con
    puntos (``indicator.id``).
    """
    if isinstance(content, dict):
        content = content.get("data", content)
    if (
        isinstance(content, list)
        and len(content) == 2
        and isinstance(content[0], dict)
        and isinstance(content[1], list)
    ):
        content = content[1]
    if not isinstance(content, list) or not all(isinstance(r, dict) for r in content):
        return None
    return content


def normalize_period(raw: str, frequency: str | None = None) -> str:
    """``2015.0`` → ``2015``; ``2015Q2`` → ``2015-Q2``; ``2015M03`` → ``2015-03``.

    Una fecha completa (``2015-04-01``, como en FRED) se reduce según ``frequency``:
    ``annual`` → ``2015``, ``quarterly`` → ``2015-Q2`` y, por defecto, ``2015-04``.
    """
    value = str(raw).strip()
    if m := re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])-\d{2}(?:[ T].*)?", value):
        year, month = m.group(1), int(m.group(2))
        if frequency == "annual":
            return year
        if frequency == "quarterly":
            return f"{year}-Q{(month - 1) // 3 + 1}"
        return f"{year}-{month:02d}"
    if re.fullmatch(r"\d{4}\.0+", value):
        return value.split(".")[0]
    if m := re.fullmatch(r"(\d{4})-?Q([1-4])", value):
        return f"{m.group(1)}-Q{m.group(2)}"
    if m := re.fullmatch(r"(\d{4})-?M?(0[1-9]|1[0-2])", value):
        return f"{m.group(1)}-{m.group(2)}"
    return value


def to_long(frame: pd.DataFrame, mapping: TabularMapping) -> pd.DataFrame:
    """Devuelve columnas ``territory``, ``indicator``, ``period`` y ``value``, más las
    opcionales de ``OPTIONAL_COLUMNS`` que declare el mapeo (nombre del territorio y
    metadatos de la serie)."""
    cols = dict(mapping.columns)
    extras = {k: cols.pop(k) for k in list(cols) if k in OPTIONAL_COLUMNS}
    if mapping.layout == TabularLayout.wide_indicators:
        extras = {k: v for k, v in extras.items() if k == "territory_name"}
    needed = list(cols.values()) + list(extras.values())
    if mapping.layout == TabularLayout.wide_indicators:
        needed += list(mapping.indicator_map)
    missing = [c for c in needed if c not in frame.columns]
    if missing:
        raise AdapterError(f"faltan columnas {missing}; hay {list(frame.columns)}")
    if mapping.fixed_territory:
        frame = frame.assign(_territory=mapping.fixed_territory)
        cols["territory"] = "_territory"
    frame = frame.rename(columns={v: f"_{k}" for k, v in extras.items()})
    extra_cols = [f"_{k}" for k in extras]
    if mapping.layout == TabularLayout.wide_indicators:
        long = frame.melt(
            id_vars=[cols["territory"], cols["period"], *extra_cols],
            value_vars=list(mapping.indicator_map),
            var_name="indicator",
            value_name="value",
        )
        long.columns = [cols["territory"], "period", *extra_cols, "indicator", "value"]
        cols["indicator"] = "indicator"
    elif mapping.layout == TabularLayout.wide_years:
        year_cols = [c for c in frame.columns if YEAR_COLUMN_RE.match(str(c))]
        if not year_cols:
            raise AdapterError("layout wide_years sin columnas de año")
        id_vars = [cols["territory"], cols["indicator"], *extra_cols]
        if mapping.last_actual_column:
            if mapping.last_actual_column not in frame.columns:
                raise AdapterError(f"falta la columna {mapping.last_actual_column}")
            id_vars.append(mapping.last_actual_column)
        long = frame.melt(
            id_vars=id_vars, value_vars=year_cols, var_name="period", value_name="value"
        )
        long["period"] = long["period"].map(lambda c: YEAR_COLUMN_RE.match(str(c)).group(1))
        if mapping.last_actual_column:
            last = pd.to_numeric(long[mapping.last_actual_column], errors="coerce")
            long = long[last.isna() | (long["period"].astype(int) <= last)]
    else:
        long = frame[
            [cols["territory"], cols["indicator"], cols["period"], cols["value"], *extra_cols]
        ].copy()
        long.columns = [cols["territory"], cols["indicator"], "period", "value", *extra_cols]
    long = long.rename(columns={cols["territory"]: "territory", cols["indicator"]: "indicator"})
    long = long[["territory", "indicator", "period", "value", *extra_cols]]
    long["period"] = long["period"].map(lambda p: normalize_period(p, mapping.frequency))
    if mapping.min_year is not None or mapping.max_year is not None:
        years = pd.to_numeric(long["period"].str.extract(r"^(\d+)")[0], errors="coerce")
        keep = years.notna()
        if mapping.min_year is not None:
            keep &= years >= mapping.min_year
        if mapping.max_year is not None:
            keep &= years <= mapping.max_year
        long = long[keep]
    cleaned = long["value"].astype(str).str.strip().str.replace(",", ".", regex=False)
    long["value"] = pd.to_numeric(cleaned, errors="coerce")
    if mapping.annual_mean:
        long = annual_means(long)
    return long


def annual_means(long: pd.DataFrame) -> pd.DataFrame:
    """Media anual de series mensuales; solo años con los 12 meses."""
    monthly = long.dropna(subset=["value"])
    monthly = monthly[monthly["period"].str.fullmatch(r"\d{4}-\d{2}")]
    monthly = monthly.assign(year=monthly["period"].str[:4])
    grouped = monthly.groupby(["territory", "indicator", "year"])["value"].agg(["mean", "count"])
    grouped = grouped[grouped["count"] == 12].reset_index()
    return pd.DataFrame(
        {
            "territory": grouped["territory"],
            "indicator": grouped["indicator"],
            "period": grouped["year"],
            "value": grouped["mean"],
        }
    )


# Traducción de las palabras de unidad más comunes de los metadatos (FMI, Banco Mundial).
UNIT_WORDS_ES = {
    "percent": "%",
    "billions": "miles de millones de",
    "millions": "millones de",
    "thousands": "miles de",
    "us dollar": "dólares estadounidenses",
    "domestic currency": "moneda nacional",
    "index": "índice",
    "persons": "personas",
}
REAL_RE = re.compile(r"\b(constant prices|volume|real)\b", re.I)
NOMINAL_RE = re.compile(r"\b(current prices|us dollar|domestic currency|cents|dollars?)\b", re.I)
GROWTH_RE = re.compile(r"percent change|annual growth|growth rate|% change", re.I)


def unit_es(unit: str, scale: str) -> str:
    """Unidad legible en español a partir de la unidad y la escala de la fuente."""
    parts = []
    for part in (scale, unit):
        part = (part or "").strip()
        if not part or part.lower() in ("units", "nan", "none"):
            continue
        parts.append(UNIT_WORDS_ES.get(part.lower(), part))
    text = " ".join(parts).removesuffix(" de")
    return text or "unidades de la fuente"


def infer_measure(name: str, unit: str) -> tuple[Measure, PriceBasis]:
    """Magnitud y base de precios de una serie a partir de su nombre y su unidad."""
    text = f"{name} {unit}"
    if GROWTH_RE.search(text) or (unit.strip().lower() == "percent" and REAL_RE.search(text)):
        basis = PriceBasis.real if REAL_RE.search(text) else PriceBasis.not_applicable
        return Measure.growth_rate, basis
    if unit.strip().lower() == "index":
        return Measure.index, PriceBasis.not_applicable
    if unit.strip().lower() == "percent" or "percent of" in text.lower():
        return Measure.ratio, PriceBasis.not_applicable
    if REAL_RE.search(text):
        return Measure.level, PriceBasis.real
    if NOMINAL_RE.search(text):
        return Measure.level, PriceBasis.nominal
    return Measure.level, PriceBasis.not_applicable


def territory_resolver(catalog: Catalog, source: SourceRecord, mapping: TabularMapping):
    """Función ``(código, nombre) → código del catálogo o None``.

    Orden: códigos propios de la fuente (``territory_map`` y ``source_codes``), código del
    catálogo, código ISO alfa-2 y, si la fuente trae el nombre, el nombre (en español o en
    inglés, como sinónimo del catálogo).
    """
    explicit = {
        t.source_codes[source.id]: t.code
        for t in catalog.territories
        if source.id in t.source_codes
    } | mapping.territory_map
    known = {t.code for t in catalog.territories}
    iso2 = {t.iso2: t.code for t in catalog.territories if t.iso2}
    names = catalog.synonym_index("territories")

    def resolve(code: object, name: object | None) -> str | None:
        code = str(code).strip()
        if code in explicit:
            return explicit[code]
        if code in known:
            return code
        if code in iso2:
            return iso2[code]
        if name is not None and str(name).strip():
            return names.get(normalize_text(str(name)))
        return None

    return resolve


@registry.adapters.register("tabular")
class TabularAdapter(BaseAdapter):
    """Aplica el ``tabular_mapping`` de la fuente y produce Observaciones."""

    formats: ClassVar[tuple[SourceFormat, ...]] = (
        SourceFormat.csv,
        SourceFormat.xlsx,
        SourceFormat.json,
    )
    extensions: ClassVar[dict[SourceFormat, tuple[str, ...]]] = {
        SourceFormat.csv: (".csv",),
        SourceFormat.xlsx: (".xlsx", ".xls"),
        SourceFormat.json: (".json",),
    }

    def run(self, source: SourceRecord, raw_dir: Path) -> AdapterOutput:
        mapping = source.tabular_mapping
        if mapping is None:
            raise AdapterError(f"{source.id}: falta tabular_mapping")
        if source.downloaded_at is None:
            raise AdapterError(f"{source.id}: falta downloaded_at")
        observations: list[Observation] = []
        warnings: list[str] = []
        self.indicators: dict[str, IndicatorDef] = {}
        for path in self.files(source, raw_dir):
            try:
                long = to_long(read_table(path, source.format, mapping), mapping)
            except AdapterError as exc:
                raise AdapterError(f"{source.id}/{path.name}: {exc}") from exc
            obs, warns = self._observations(source, mapping, long, path.name)
            observations += obs
            warnings += warns
        return AdapterOutput(
            observations=observations,
            warnings=warnings,
            indicators=sorted(self.indicators.values(), key=lambda i: i.id),
        )

    def _source_indicators(
        self, source: SourceRecord, mapping: TabularMapping, long: pd.DataFrame
    ) -> dict[str, IndicatorDef]:
        """Indicadores propios de la fuente para las series sin ``indicator_map``, con el
        nombre y la unidad de sus metadatos. Sin nombre en la fuente no se crea ninguno,
        ni para niveles reales, que necesitan un año base que los metadatos no dan."""
        if "_indicator_name" not in long:
            return {}
        rows = long[~long["indicator"].isin(mapping.indicator_map)].drop_duplicates("indicator")
        own = f"{source.id}__"  # los de una ingesta anterior de esta fuente no cuentan
        taken = {
            term
            for kind in ("indicators", "indicators_en")
            for term, ind_id in self.catalog.synonym_index(kind).items()
            if not ind_id.startswith(own)
        }
        out: dict[str, IndicatorDef] = dict(self.indicators)
        for row in rows.to_dict("records"):
            code = str(row["indicator"])
            if code in out:
                continue
            name = str(row["_indicator_name"]).strip() or code
            unit = str(row.get("_indicator_unit") or "")
            scale = str(row.get("_indicator_scale") or "")
            measure, basis = infer_measure(name, unit)
            if basis == PriceBasis.real and measure != Measure.growth_rate:
                continue
            if normalize_text(name) in taken:
                name = f"{name} ({code})"
            taken.add(normalize_text(name))
            slug = re.sub(r"[^a-z0-9]+", "_", code.lower()).strip("_")
            out[code] = IndicatorDef(
                id=f"{source.id}__{slug}",
                name_es=name,
                name_en=name,
                description_es=f"Serie {code} de {source.title}, con el nombre de la fuente.",
                measure=measure,
                price_basis=basis,
                unit=unit_es(unit, scale),
                aggregation=Aggregation.none,
                synonyms_en=[name],
                note_es="Indicador propio de la fuente: nombre y unidad tal como los publica.",
            )
        return out

    def _observations(
        self, source: SourceRecord, mapping: TabularMapping, long: pd.DataFrame, filename: str
    ) -> tuple[list[Observation], list[str]]:
        warnings: list[str] = []
        long = long.dropna(subset=["value"])
        auto = self._source_indicators(source, mapping, long)
        self.indicators.update(auto)
        unmapped = long[
            ~long["indicator"].isin(mapping.indicator_map) & ~long["indicator"].isin(auto)
        ]
        if len(unmapped):
            n_series = unmapped["indicator"].nunique()
            warnings.append(
                f"{source.id}/{filename}: {n_series} series sin indicator_map ignoradas: la "
                f"fuente no da su nombre (indicator_name) o son niveles reales sin año base "
                f"({len(unmapped)} filas)"
            )
        long = long[long["indicator"].isin(mapping.indicator_map) | long["indicator"].isin(auto)]
        resolve = territory_resolver(self.catalog, source, mapping)
        names = long["_territory_name"] if "_territory_name" in long else [None] * len(long)
        long = long.assign(
            territory_code=[
                resolve(code, name) for code, name in zip(long["territory"], names, strict=True)
            ]
        )
        unknown = long[long["territory_code"].isna()]
        if len(unknown):
            names = sorted(unknown["territory"].astype(str).unique())[:5]
            warnings.append(
                f"{source.id}/{filename}: {len(unknown)} filas de territorios fuera del catálogo "
                f"ignoradas (p. ej. {names})"
            )
        long = long[long["territory_code"].notna()]

        observations = []
        for row in long.itertuples(index=False):
            if row.indicator in mapping.indicator_map:
                indicator_id = mapping.indicator_map[row.indicator]
                indicator = self.catalog.indicator(indicator_id)
            else:
                indicator = auto[row.indicator]
                indicator_id = indicator.id
            if indicator is None:
                raise AdapterError(f"{source.id}: indicador «{indicator_id}» fuera del catálogo")
            try:
                frequency, year = parse_period(row.period)
            except ValueError as exc:
                raise AdapterError(f"{source.id}/{filename}: {exc}") from exc
            observations.append(
                Observation(
                    source_id=source.id,
                    series_code=str(row.indicator),
                    indicator_id=indicator_id,
                    territory=row.territory_code,
                    period=row.period,
                    frequency=frequency,
                    year=year,
                    value=float(row.value) * mapping.value_scale.get(indicator_id, 1.0),
                    unit=mapping.unit_overrides.get(indicator_id, indicator.unit),
                    measure=indicator.measure,
                    price_basis=indicator.price_basis,
                    base_year=mapping.base_years.get(indicator_id, indicator.base_year),
                    downloaded_at=source.downloaded_at,
                )
            )
        return observations, warnings
