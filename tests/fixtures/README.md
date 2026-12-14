# Datos sintéticos de prueba

**Todo lo que hay en esta carpeta es inventado.** Los textos y las cifras son ficticios y solo sirven para probar el código. No describen hechos ni valores reales y no deben usarse fuera de los tests.

| Archivo | Uso |
|---|---|
| `sources.yaml` | Inventario de test con cuatro fuentes activas |
| `raw/fx_texts/` | Dos TXT inventados (Bretton Woods y crisis de 2008) |
| `raw/fx_unemployment/` | CSV ancho con una tasa de desempleo ficticia de ESP, 2005–2016 |
| `raw/fx_gdp/` | CSV largo con un PIB real ficticio de ESP, DEU y FRA |
| `raw/fx_gdp_alt/` | Segundo CSV largo que repite valores con diferencias, para provocar conflictos |
| `extra/` | Textos que algunos tests añaden a un proyecto propio (`fresh_project`), no a la fixture compartida: `great_depression_en.txt` (inglés, búsqueda bilingüe) |

`tests/conftest.py` copia estos archivos a un proyecto temporal; nunca se escriben en `data/`.
