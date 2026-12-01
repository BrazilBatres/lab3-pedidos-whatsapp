# Prueba: MLflow caído y recuperación

Ejecutada el 2026-11-30 22:33 contra la API local (mismo código que la imagen) con `eval/sondear_api.py`.

| momento | /health | motivo | HTTP | estado pedido | total | latencia |
|---|---|---|---|---|---|---|
| 1. MLflow arriba | ok |  | 200 | requiere_revision | 840.0 | 3.75 s |
| 2. MLflow detenido | degradado | MLflow no disponible en http://localhost:5000: ConnectTimeout | 200 | requiere_revision | 840.0 | 3.46 s |
| 3. MLflow detenido (2.ª solicitud) | degradado | MLflow no disponible en http://localhost:5000: ConnectTimeout | 200 | requiere_revision | 840.0 | 3.39 s |
| 4. MLflow reiniciado (sin reiniciar la API) | ok |  | 200 | requiere_revision | 840.0 | 3.61 s |

Conclusión: con MLflow detenido la API siguió respondiendo 200 con el pedido correcto y la misma
latencia (no espera a MLflow: el monitor apaga el trazado), y `/health` reportó `degradado` con el
motivo. Al volver MLflow, `/health` regresó a `ok` y el trazado se reactivó solo, sin reiniciar la API.
La misma lógica se verificó en Docker antes (al iniciar, la API respondió `degradado` mientras MLflow
creaba su base y pasó a `ok` sola) y está cubierta por `tests/test_api.py::test_health_degradado_si_mlflow_cae`.
