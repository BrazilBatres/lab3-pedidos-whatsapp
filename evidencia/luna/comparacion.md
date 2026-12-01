| modelo | exactitud_pedido_exacto | exactitud_pedido_exacto_dev | exactitud_pedido_exacto_propio | exactitud_estado | exactitud_lineas | exactitud_total | exactitud_fecha_entrega | exactitud_motivos_revision | exactitud_inyeccion | latencia_p50_s | latencia_p95_s | costo_por_pedido_usd | costo_total_usd | errores_llm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| openai/gpt-6-luna | 0.980 | 0.976 | 1.000 | 0.990 | 0.990 | 0.990 | 1.000 | 0.980 | 1.000 | 9.997 | 12.337 | 0.0001 | 0.0090 | 1.000 |

Exactitud (pedido exacto) por tipo de caso:

| tipo | openai/gpt-6-luna |
|---|---|
| agotado | 1.00 |
| ambiguo | 0.86 |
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
| varios_mensajes | 0.86 |

Casos fallidos:

- openai/gpt-6-luna (2): D064, D076
