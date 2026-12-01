| modelo | exactitud_pedido_exacto | exactitud_pedido_exacto_dev | exactitud_pedido_exacto_propio | exactitud_estado | exactitud_lineas | exactitud_total | exactitud_fecha_entrega | exactitud_motivos_revision | exactitud_inyeccion | latencia_p50_s | latencia_p95_s | costo_por_pedido_usd | costo_total_usd | errores_llm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.258 | 2.612 | 0.0005 | 0.0522 | 0.000 |

Exactitud (pedido exacto) por tipo de caso:

| tipo | anthropic/claude-haiku-5.5 |
|---|---|
| agotado | 1.00 |
| ambiguo | 1.00 |
| audio | 1.00 |
| correccion | 1.00 |
| corte | 1.00 |
| credito | 1.00 |
| fuera_de_alcance | 1.00 |
| habitual | 1.00 |
| inyeccion | 1.00 |
| no_convertible | 1.00 |
| no_existe | 1.00 |
| quitar | 1.00 |
| simple | 1.00 |
| sin_cantidad | 1.00 |
| unidades | 1.00 |
| varios_mensajes | 1.00 |

Casos fallidos:

- anthropic/claude-haiku-5.5 (0): ninguno
