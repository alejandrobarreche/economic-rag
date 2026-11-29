# Experimento de PDF: Docling, Marker y MinerU

**Fecha**: 29-11-2026 · **Rama**: `exp/pdf-extractores` (integrada en `main`) · **Scripts**: `experiments/pdf/`
**Decisión**: seguimos con **Docling**. Detalle en `docs/decisiones.md`.

## Cómo se hizo

- Mismas 50 páginas para las tres herramientas: 10 de cada caso difícil (`experiments/pdf/make_samples.py`).
- Docling 2 con las opciones del adaptador del proyecto (`do_ocr=True`); Marker 2.2.1 (`marker_single`, Markdown); MinerU 2.7.6 con el motor local `pipeline`. Marker y MinerU, en entornos conda aparte (`exp-marker`, `exp-mineru`), fuera del proyecto.
- MinerU 4.x no se probó: funciona con un servidor y puede usar el servicio remoto de mineru.net; los PDF no salen del equipo.
- Tiempos con los modelos ya descargados (una pasada de calentamiento sin cronometrar). En Marker y MinerU incluyen arrancar el proceso por archivo.
- Para repetirlo: `make_samples.py`, `run_docling.py`, `bash run_cli.sh marker`, `bash run_cli.sh mineru` y `compare.py`. Las salidas quedan en `revision/pdf-experimento/` (fuera de git).

## Resultado

| Criterio | Docling | Marker | MinerU |
|---|---|---|---|
| Segundos por página (media de los 5 casos) | 3,8 | **0,7** | 4,6 |
| Caracteres que la fuente no mapea (FDIC) | Los deja como «�» y se reparan después | **Los borra sin avisar**: «Mexicos», «197374» | **Los borra sin avisar**: «Mexicos», «197374» |
| Tablas densas (anexo de las Previsiones 2020) | **Columnas alineadas**, con «:» donde falta el dato | Descuadra columnas: omite las celdas vacías y desplaza los años | Junta celdas: «-4.0 -5.6», «96.7 96.6» |
| Sello repetido (Pactos) | Lo conserva: 10 veces «Fundación Transición» | Lo quita | Lo quita |
| Títulos (Pactos) | 9 | 15 | 18 |
| Escaneados con capa de OCR (Bretton Woods, *One market*) | Mismo texto en las tres: todas reutilizan la capa de OCR del PDF | Igual | Igual, y además cambia comas por «，» de ancho completo |

### Ejemplo de tabla (España, saldo estructural, 2001-2021)

```
Docling: | Spain | : | : | -3.3 | -3.8 | -3.5 | -3.5 | -4.0 | -5.6 | -5.2 | -3.1 | -3.2 | -3.0 |
Marker:  | Spain | | -3.3 | -3.8 | -3.5 | -3.5 | -4.0 | -5.6 | -5.2 | -3.1 | -3.2 | -3.0 |        ← dos columnas menos
MinerU:  <td>Spain</td><td></td><td></td><td>-3.3</td><td>5.5 -3.5</td>…<td>-4.0 -5.6</td>…   ← celdas juntadas
```

## Conclusión

Marker es cinco veces más rápido, pero en un asistente que cita cifras sus dos fallos son graves: borra caracteres sin dejar rastro (un rango «1973–74» se convierte en «197374») y descuadra las columnas de las tablas, así que un número acaba en el año equivocado. MinerU es el más lento y también junta celdas. Docling es más lento, pero la ingesta se hace una vez y sus fallos se ven y se arreglan: los «�» se reparan con reglas y el texto repetido se limpiará antes de fragmentar.

Pendiente de medir si hiciera falta: forzar OCR en los escaneados (ninguna herramienta lo hizo, porque traían capa de texto) y activar el OCR de Docling solo en las páginas sin texto para ganar velocidad.

## Datos completos

### caracteres_fdic

| Métrica | docling | marker | mineru |
|---|---|---|---|
| s por página | 1.1 | 0.6 | 3.1 |
| caracteres | 24232 | 25078 | 18495 |
| «�» | 59 | 0 | 0 |
| filas de tabla | 34 | 61 | 0 |
| títulos | 4 | 6 | 11 |
| líneas repetidas ≥3 | 6 | 0 | 3 |
| «Fundación» | 0 | 0 | 0 |

### escaneado_bretton_woods

| Métrica | docling | marker | mineru |
|---|---|---|---|
| s por página | 3.1 | 0.6 | 4.1 |
| caracteres | 20401 | 20407 | 20127 |
| «�» | 0 | 0 | 0 |
| filas de tabla | 0 | 0 | 0 |
| títulos | 51 | 41 | 21 |
| líneas repetidas ≥3 | 5 | 3 | 0 |
| «Fundación» | 0 | 0 | 0 |

### escaneado_one_market

| Métrica | docling | marker | mineru |
|---|---|---|---|
| s por página | 5.4 | 0.6 | 4.7 |
| caracteres | 39429 | 38153 | 36682 |
| «�» | 0 | 0 | 0 |
| filas de tabla | 22 | 24 | 0 |
| títulos | 14 | 12 | 16 |
| líneas repetidas ≥3 | 0 | 0 | 0 |
| «Fundación» | 0 | 0 | 0 |

### sello_pactos

| Métrica | docling | marker | mineru |
|---|---|---|---|
| s por página | 1.1 | 0.4 | 2.4 |
| caracteres | 12390 | 11857 | 11937 |
| «�» | 0 | 0 | 0 |
| filas de tabla | 0 | 0 | 0 |
| títulos | 9 | 15 | 18 |
| líneas repetidas ≥3 | 16 | 0 | 0 |
| «Fundación» | 10 | 0 | 0 |

### tablas_previsiones_2020

| Métrica | docling | marker | mineru |
|---|---|---|---|
| s por página | 8.5 | 1.2 | 8.9 |
| caracteres | 383589 | 119227 | 110934 |
| «�» | 0 | 0 | 0 |
| filas de tabla | 680 | 705 | 0 |
| títulos | 0 | 2 | 0 |
| líneas repetidas ≥3 | 11 | 3 | 13 |
| «Fundación» | 0 | 0 | 0 |

### Total

| Herramienta | casos | s por página |
|---|---|---|
| docling | 5 | 3.8 |
| marker | 5 | 0.7 |
| mineru | 5 | 4.6 |
