"""Adaptador tabular: CSV, Excel y JSON en formato largo, con años o con indicadores en columnas."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import ClassVar

import pandas as pd

from memoria import registry
from memoria.contracts import (
    Observation,
    SourceFormat,
    SourceRecord,
    TabularLayout,
    TabularMapping,
    parse_period,
)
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
    """Devuelve columnas ``territory``, ``indicator``, ``period`` y ``value``."""
    cols = dict(mapping.columns)
    needed = list(cols.values())
    if mapping.layout == TabularLayout.wide_indicators:
        needed += list(mapping.indicator_map)
    missing = [c for c in needed if c not in frame.columns]
    if missing:
        raise AdapterError(f"faltan columnas {missing}; hay {list(frame.columns)}")
    if mapping.fixed_territory:
        frame = frame.assign(_territory=mapping.fixed_territory)
        cols["territory"] = "_territory"
    if mapping.layout == TabularLayout.wide_indicators:
        long = frame.melt(
            id_vars=[cols["territory"], cols["period"]],
            value_vars=list(mapping.indicator_map),
            var_name="indicator",
            value_name="value",
        )
        long.columns = [cols["territory"], "period", "indicator", "value"]
        cols["indicator"] = "indicator"
    elif mapping.layout == TabularLayout.wide_years:
        year_cols = [c for c in frame.columns if YEAR_COLUMN_RE.match(str(c))]
        if not year_cols:
            raise AdapterError("layout wide_years sin columnas de año")
        id_vars = [cols["territory"], cols["indicator"]]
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
        long = frame[[cols["territory"], cols["indicator"], cols["period"], cols["value"]]].copy()
        long.columns = [cols["territory"], cols["indicator"], "period", "value"]
    long = long.rename(columns={cols["territory"]: "territory", cols["indicator"]: "indicator"})
    long = long[["territory", "indicator", "period", "value"]]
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
        for path in self.files(source, raw_dir):
            try:
                long = to_long(read_table(path, source.format, mapping), mapping)
            except AdapterError as exc:
                raise AdapterError(f"{source.id}/{path.name}: {exc}") from exc
            obs, warns = self._observations(source, mapping, long, path.name)
            observations += obs
            warnings += warns
        return AdapterOutput(observations=observations, warnings=warnings)

    def _observations(
        self, source: SourceRecord, mapping: TabularMapping, long: pd.DataFrame, filename: str
    ) -> tuple[list[Observation], list[str]]:
        warnings: list[str] = []
        long = long.dropna(subset=["value"])
        unmapped = long[~long["indicator"].isin(mapping.indicator_map)]
        if len(unmapped):
            n_series = unmapped["indicator"].nunique()
            warnings.append(
                f"{source.id}/{filename}: {n_series} series sin indicator_map ignoradas "
                f"({len(unmapped)} filas)"
            )
        long = long[long["indicator"].isin(mapping.indicator_map)]
        known_codes = {t.code for t in self.catalog.territories}
        # Códigos con los que la fuente publica agregados (territories.yaml: source_codes).
        territory_map = {
            t.source_codes[source.id]: t.code
            for t in self.catalog.territories
            if source.id in t.source_codes
        } | mapping.territory_map
        long = long.assign(territory_code=long["territory"].map(lambda t: territory_map.get(t, t)))
        unknown = long[~long["territory_code"].isin(known_codes)]
        if len(unknown):
            names = sorted(unknown["territory"].unique())[:5]
            warnings.append(
                f"{source.id}/{filename}: {len(unknown)} filas de territorios fuera del catálogo "
                f"ignoradas (p. ej. {names})"
            )
        long = long[long["territory_code"].isin(known_codes)]

        observations = []
        for row in long.itertuples(index=False):
            indicator_id = mapping.indicator_map[row.indicator]
            indicator = self.catalog.indicator(indicator_id)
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
