| modelo | exactitud_pedido_exacto | exactitud_pedido_exacto_dev | exactitud_pedido_exacto_propio | exactitud_estado | exactitud_lineas | exactitud_total | exactitud_fecha_entrega | exactitud_motivos_revision | exactitud_inyeccion | latencia_p50_s | latencia_p95_s | costo_por_pedido_usd | costo_total_usd | errores_llm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-haiku-5.5 | 0.888 | 0.881 | 0.929 | 0.918 | 0.888 | 0.888 | 1.000 | 0.888 | 1.000 | 1.244 | 2.743 | 0.0005 | 0.0503 | 1.000 |
| openai/gpt-6-luna | 0.204 | 0.238 | 0.000 | 0.449 | 0.265 | 0.265 | 0.939 | 0.245 | 0.000 | 0.764 | 1.822 | 0.0000 | 0.0020 | 78.000 |

Exactitud (pedido exacto) por tipo de caso:

| tipo | anthropic/claude-haiku-5.5 | openai/gpt-6-luna |
|---|---|---|
| agotado | 1.00 | 0.00 |
| ambiguo | 1.00 | 0.57 |
| audio | 0.75 | 0.25 |
| correccion | 0.75 | 0.12 |
| corte | 1.00 | 0.00 |
| credito | 0.60 | 0.20 |
| fuera_de_alcance | 1.00 | 0.17 |
| habitual | 0.78 | 0.22 |
| inyeccion | 1.00 | 0.00 |
| no_convertible | 1.00 | 0.00 |
| no_existe | 1.00 | 0.00 |
| quitar | 1.00 | 0.00 |
| simple | 0.84 | 0.42 |
| sin_cantidad | 1.00 | 0.25 |
| unidades | 1.00 | 0.10 |
| varios_mensajes | 0.86 | 0.00 |

Casos fallidos:

- anthropic/claude-haiku-5.5 (11): D012, D023, D029, D031, D043, D054, D057, D063, D070, D072, P012
- openai/gpt-6-luna (78): D021, D022, D023, D024, D025, D026, D027, D028, D029, D030, D031, D032, D033, D034, D035, D036, D037, D038, D039, D040, D041, D042, D043, D044, D045, D046, D047, D048, D049, D050, D051, D052, D053, D054, D055, D056, D057, D058, D059, D060, D061, D062, D063, D064, D065, D066, D067, D068, D069, D070, D071, D072, D073, D074, D075, D076, D077, D078, D079, D080, D081, D082, D083, D084, P001, P002, P003, P004, P005, P006, P007, P008, P009, P010, P011, P012, P013, P014
