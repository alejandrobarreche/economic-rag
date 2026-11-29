"""Compara la salida de Docling, Marker y MinerU sobre las muestras.

Uso: python experiments/pdf/compare.py
Lee revision/pdf-experimento/<herramienta>/<caso>.md y tiempos.json y escribe
revision/pdf-experimento/resultados.md con una tabla por caso.
"""

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "revision" / "pdf-experimento"
TOOLS = ["docling", "marker", "mineru"]
PAGES = 10


def metrics(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    repeated = Counter(ln for ln in lines if len(ln) > 8)
    return {
        "caracteres": len(text),
        "«�»": text.count("�"),
        "filas de tabla": sum(
            1 for ln in lines if ln.startswith("|") and not set(ln) <= set("|-: ")
        ),
        "títulos": sum(1 for ln in lines if ln.startswith("#")),
        "líneas repetidas ≥3": sum(n for n in repeated.values() if n >= 3),
        "«Fundación»": len(re.findall(r"Fundaci[oó]n", text)),
    }


def load_times(tool: str) -> dict:
    path = BASE / tool / "tiempos.json"
    return json.loads(path.read_text()) if path.exists() else {}


def main() -> None:
    cases = sorted(p.stem for p in (BASE / "muestras").glob("*.pdf"))
    times = {t: load_times(t) for t in TOOLS}
    out = [
        "# Experimento de PDF: Docling, Marker y MinerU",
        "",
        "10 páginas por caso. Tiempo de Marker y MinerU por proceso (incluye cargar modelos).",
        "",
    ]
    summary = {t: [0.0, 0] for t in TOOLS}
    for case in cases:
        out += [
            f"## {case}",
            "",
            "| Métrica | " + " | ".join(TOOLS) + " |",
            "|---|" + "---|" * len(TOOLS),
        ]
        rows: dict[str, list[str]] = {"s por página": []}
        for tool in TOOLS:
            sec = times[tool].get(case)
            rows["s por página"].append(f"{sec / PAGES:.1f}" if sec else "—")
            if sec:
                summary[tool][0] += sec
                summary[tool][1] += 1
            md = BASE / tool / f"{case}.md"
            m = metrics(md.read_text(encoding="utf-8")) if md.exists() else {}
            for key in (
                "caracteres",
                "«�»",
                "filas de tabla",
                "títulos",
                "líneas repetidas ≥3",
                "«Fundación»",
            ):
                rows.setdefault(key, []).append(str(m.get(key, "—")))
        out += [f"| {k} | " + " | ".join(v) + " |" for k, v in rows.items()] + [""]
    out += ["## Total", "", "| Herramienta | casos | s por página |", "|---|---|---|"]
    for tool, (sec, n) in summary.items():
        out.append(f"| {tool} | {n} | {sec / (n * PAGES):.1f} |" if n else f"| {tool} | 0 | — |")
    (BASE / "resultados.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
