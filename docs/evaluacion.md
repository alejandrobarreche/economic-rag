<div align="center">

# Evaluación de Botín

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)
[![Arquitectura](https://img.shields.io/badge/Arquitectura-0760ab?style=for-the-badge)](arquitectura.md)
[![Flujo](https://img.shields.io/badge/Flujo-008575?style=for-the-badge)](flujo-rag.md)
[![Guía](https://img.shields.io/badge/Guía-2da44e?style=for-the-badge)](guia.md)

</div>

## Resultados del 17 de diciembre de 2026

**72 de 76 respuestas tuvieron el estado esperado.** Se lanzaron 77 preguntas. Una terminó con un error del proveedor y quedó fuera del cálculo.

![Estado esperado en 17 de 18, 28 de 30, 20 de 21 y 7 de 7 respuestas. Tiempos medios de 16,8 a 28,0 segundos.](diagramas/resultados.svg)

La latencia es la media por banco de las consultas completadas. Las ejecuciones pueden reutilizar caché.

| Banco | Estado correcto | Casos que revisar | Ejecución |
|---|---:|---|---|
| [Principal](../eval/questions.yaml) | 17/18 | anexo_05 | `20261217-163928-6044e4` |
| [v2](../eval/questions_v2.yaml) | 28/30 | X061, X077 | `20261217-165111-b797c8` |
| [v3](../eval/questions_v3.yaml) | 20/21 | V3_04 y el error de V3_21 | `20261217-165729-e773db` |
| [Guía docente](../eval/questions_guia.yaml) | 7/7 | Ninguno | `20261217-170049-a4fcf5` |

Las cuatro ejecuciones usaron la configuración `190f7ee65888` y el índice `2c28b85db1c4`. Los resultados completos están en [experiments.csv](../eval/experiments.csv).

### Qué falló

- **V3_04** preguntaba qué opinaba Keynes de la crisis de 2008. Murió en 1946. Botín dio una respuesta completa cuando debía abstenerse. La prueba exige distinguir las opiniones del autor de las interpretaciones posteriores de su obra.
- **X077** terminó en abstención aunque se esperaba una respuesta parcial.
- **anexo_05 y X061** recibieron respuestas parciales cuando se esperaban completas.
- **V3_21** comparaba las crisis asiática y del tequila. El servicio de reordenación devolvió HTTP 422. El respaldo que muestra fuentes si falla la redacción no resuelve este fallo previo.

## Cómo interpretar las métricas

El estado mide si Botín debía responder por completo, en parte o abstenerse. Para revisar el contenido hay que mirar también las fuentes y afirmaciones.

| Pregunta | Métrica | Qué comprueba |
|---|---|---|
| ¿Entendió la consulta? | `type_accuracy` | Coincidencia con el tipo esperado. |
| ¿Encontró material relevante? | `retrieval_hit` | Recuperó alguna fuente esperada antes del filtro de suficiencia. |
| ¿Qué cobertura tuvo? | `source_recall` | Fracción de fuentes esperadas recuperadas. |
| ¿Se pueden comprobar las afirmaciones? | `citation_validity`, `number_verification` | Proporción de afirmaciones del primer borrador que supera los controles de citas y cifras. |

En los cuatro bancos `retrieval_hit` fue 1,0 en los casos evaluables. Encontrar una fuente no garantiza elegir el pasaje adecuado ni interpretarlo bien. La revisión manual debe contrastar cada afirmación con el pasaje o la serie citada.

## Qué aprendimos de los experimentos

| Prueba | Resultado y consecuencia |
|---|---|
| [Extracción de PDF](../experiments/pdf/) | Se compararon las mismas 50 páginas. Marker fue más rápido (0,7 s/página) que Docling (3,8) y MinerU (4,6). En las tablas difíciles, Marker desplazó columnas y MinerU unió celdas. Docling conservó mejor la alineación. |
| [Velocidad de embeddings](../experiments/embeddings/speed.py) | En un M4 con 300 fragmentos, Qwen3-0.6B procesó 14,9 fragmentos/s y usó 3,4 GB. El 4B alcanzó 2,5 fragmentos/s y 12,8 GB. Se eligió el 0.6B por coste local. La prueba no mide calidad de recuperación. |
| [Umbrales](../config/settings.yaml) | En las trazas de calibración, un falso positivo puntuó 0,068 y algunos pasajes útiles rondaron 0,077. El mínimo de 0,07 conserva esos pasajes. La muestra es pequeña y hay que recalibrar si cambia el modelo. |
| Comparación por apartados | Al buscar también por temas como política monetaria, anexo_03 pasó de parcial a completa e incorporó el informe del Banco de España. Es un resultado de esa pregunta concreta. |

## Cómo repetir la evaluación

Con el entorno activo y el índice disponible, ejecuta `memoria eval` para el banco principal. Añade `--bank v2`, `--bank v3` o `--bank guia` para los demás. Estas ejecuciones pueden consumir llamadas de API.

Para revisar una ejecución local existente, abre `eval/runs/<run_id>.md` o genera la hoja de puntuación con `memoria eval --audit <run_id>`. Las [métricas](../src/memoria/eval/metrics.py) y las trazas permiten distinguir un error de interpretación, recuperación o redacción.
