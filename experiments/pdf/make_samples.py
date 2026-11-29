"""Recorta las muestras del experimento de PDF: 10 páginas de cada caso difícil.

Uso: python experiments/pdf/make_samples.py  (entorno economic-rag)
Salida: revision/pdf-experimento/muestras/<caso>.pdf (fuera de git).
"""

from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "revision" / "pdf-experimento" / "muestras"

# caso: (archivo de data/raw, primera página, última página, qué pone a prueba)
CASES = {
    "escaneado_bretton_woods": (
        "bretton_woods_final_act/036_17_0004.pdf",
        20,
        29,
        "escaneado de 1944 con capa de texto",
    ),
    "escaneado_one_market": (
        "ec_one_market_one_money/publication7454_en.pdf",
        55,
        64,
        "escaneado de 1990, OCR completo",
    ),
    "tablas_previsiones_2020": (
        "ec_spring_forecast_2020/ip125_en.pdf",
        200,
        209,
        "anexo estadístico, tablas densas",
    ),
    "caracteres_fdic": ("fdic_ldc_debt_crisis/191_210.pdf", 1, 10, "fuente sin mapa Unicode («�»)"),
    "sello_pactos": (
        "pactos_moncloa/TextoIntegroPactosMoncloa.pdf",
        1,
        10,
        "español, sello repetido en cada página",
    ),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (rel, first, last, _) in CASES.items():
        src = pdfium.PdfDocument(ROOT / "data" / "raw" / rel)
        dst = pdfium.PdfDocument.new()
        dst.import_pages(src, list(range(first - 1, min(last, len(src)))))
        dst.save(OUT / f"{name}.pdf")
        print(name, len(dst), "páginas")


if __name__ == "__main__":
    main()
