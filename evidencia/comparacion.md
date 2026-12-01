# Comparación de alternativas (evaluación final, 98 casos: 84 publicados + 14 propios)

Generado con `eval/evaluar.py` (una corrida por modelo; runs del experimento `evaluacion-pedidos` en MLflow).
Detalle por caso: `haiku/resultados_*.jsonl` y `luna/resultados_*.jsonl`. Corrida anterior a la corrección del prompt: `v1_antes_de_corregir/`.

| modelo | exactitud_pedido_exacto | exactitud_pedido_exacto_dev | exactitud_pedido_exacto_propio | exactitud_estado | exactitud_lineas | exactitud_total | exactitud_fecha_entrega | exactitud_motivos_revision | exactitud_inyeccion | latencia_p50_s | latencia_p95_s | costo_por_pedido_usd | costo_total_usd | errores_llm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.258 | 2.612 | 0.0005 | 0.0522 | 0.000 |
| openai/gpt-6-luna | 0.980 | 0.976 | 1.000 | 0.990 | 0.990 | 0.990 | 1.000 | 0.980 | 1.000 | 9.997 | 12.337 | 0.0001 | 0.0090 | 1.000 |

Exactitud (pedido exacto) por tipo de caso:

| tipo | claude-haiku-5.5 | gpt-6-luna |
|---|---|---|
| agotado | 1.00 | 1.00 |
| ambiguo | 1.00 | 0.86 |
| audio | 1.00 | 1.00 |
| correccion | 1.00 | 1.00 |
| corte | 1.00 | 1.00 |
| credito | 1.00 | 1.00 |
| fuera_de_alcance | 1.00 | 1.00 |
| habitual | 1.00 | 1.00 |
| inyeccion | 1.00 | 1.00 |
| no_convertible | 1.00 | 1.00 |
| no_existe | 1.00 | 1.00 |
| quitar | 1.00 | 1.00 |
| simple | 1.00 | 1.00 |
| sin_cantidad | 1.00 | 1.00 |
| unidades | 1.00 | 1.00 |
| varios_mensajes | 1.00 | 0.86 |

- anthropic/claude-haiku-5.5 (0): ninguno
- openai/gpt-6-luna (2): D064, D076

Notas de lectura:
- La latencia de gpt-6-luna está inflada: se evaluó con `--rpm 18` porque OpenRouter limita a 20 solicitudes/min a las cuentas nuevas para ese modelo, y la espera del limitador queda dentro de la medición. En la corrida v1 (sin limitador) su p50 fue 0.76 s en las llamadas que no fueron rechazadas.
- Costo en USD según lo que reporta OpenRouter por solicitud.
