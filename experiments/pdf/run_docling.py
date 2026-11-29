"""Docling sobre las muestras, con las mismas opciones que el adaptador PDF del proyecto.

Uso: python experiments/pdf/run_docling.py  (entorno economic-rag)
Salida: revision/pdf-experimento/docling/<caso>.md y tiempos.json
"""

import json
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "revision" / "pdf-experimento"


def main() -> None:
    out = BASE / "docling"
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=PdfPipelineOptions(do_ocr=True))
        }
    )
    times = {"_carga_s": 0.0}
    for pdf in sorted((BASE / "muestras").glob("*.pdf")):
        t0 = time.perf_counter()
        doc = converter.convert(pdf).document
        (out / f"{pdf.stem}.md").write_text(doc.export_to_markdown(), encoding="utf-8")
        times[pdf.stem] = round(time.perf_counter() - t0, 1)
        print(pdf.stem, times[pdf.stem], "s", flush=True)
    times["_total_s"] = round(time.perf_counter() - start, 1)
    (out / "tiempos.json").write_text(json.dumps(times, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
