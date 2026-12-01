# NovaDistribuidora · Toma de pedidos por WhatsApp (Lab 3)

API que convierte los mensajes informales de los tenderos en **pedidos estructurados, correctos y
verificables**: líneas con precio, descuento y subtotal, total, fecha de entrega, sustituciones,
pendientes y motivos de revisión, más una confirmación para el cliente.

**Arquitectura en una línea:** el LLM (LangChain + OpenRouter, salida estructurada) solo
*interpreta* qué productos, cantidades y unidades menciona el cliente; un motor de reglas en Python,
con pruebas, *decide* todo lo de negocio. Cada solicitud deja una traza en MLflow.

```
POST /v1/pedidos/interpretar
  └─ api.py (valida → 404/422)
      └─ servicio.py  ── span MLflow "interpretar_pedido" (si MLflow está disponible)
          ├─ llm.py     LLM → Extraccion {texto, candidatos[sku], cantidad, unidad, accion}
          └─ reglas.py  filtra SKU contra catálogo → unidades → lo de siempre → sustitutos
                        → escalas → total → crédito → fecha → estado → mensaje_cliente
```

## 1. Levantar el producto

Requisitos: Docker con Docker Compose y una clave de [OpenRouter](https://openrouter.ai/keys).

1. **Datos**: descomprima el archivo publicado en el GES en la carpeta `datos_publicados/` en la
   raíz del repositorio, de modo que queden `datos_publicados/datos/productos.parquet`,
   `datos_publicados/politicas.md`, `datos_publicados/ejemplos/mensajes_dev.jsonl`, etc.
   (Otra ubicación: cambie `DATOS_HOST` en `.env`). Los datos se montan en solo lectura; no
   forman parte de la imagen ni del repositorio.
2. **Credenciales**:
   ```powershell
   Copy-Item .env.example .env      # Linux/macOS: cp .env.example .env
   ```
   y reemplace `OPENROUTER_API_KEY` por su clave. El modelo entregado está en `MODELO_LLM`.
3. **Levantar**:
   ```bash
   docker compose up -d --build
   ```
   - API: <http://localhost:8000> (documentación interactiva en `/docs`)
   - MLflow: <http://localhost:5000> (experimento `pedidos-whatsapp` → pestaña *Traces*)

   La primera vez MLflow tarda ~1–2 min en crear su base; mientras tanto la API ya responde y
   `/health` dice `degradado`. No hace falta ninguna intervención manual.

Prueba rápida:
```bash
curl -s localhost:8000/health
curl -s -X POST localhost:8000/v1/pedidos/interpretar -H "Content-Type: application/json" \
  -d '{"cliente_id":"C001","fecha_hora":"2026-11-23T15:20","mensajes":["Buenas, mándeme 2 fardos de kola 600, una caja de aceite","y 48 latas de energía max"]}'
```

## 2. Contrato

Según el Anexo del enunciado. Detalles de implementación:
- `422` con `{"detail": "Solicitud inválida. <campo>: <motivo>", "errores": [...]}` para campos
  faltantes, lista de mensajes vacía (o solo espacios), fecha mal formada, tipos incorrectos o JSON inválido.
- `404` si el `cliente_id` no existe.
- `GET /health`: `{"estado": "ok"}` o `{"estado": "degradado", "motivo": "..."}` (MLflow caído,
  clave no configurada o datos no montados). Siempre 200.
- Si el LLM falla (timeout, error de proveedor, salida inválida) tras el modelo de respaldo, la
  respuesta es 200 con `requiere_revision` y sin líneas: nunca se adivina.

## 3. Pruebas (sin LLM)

```bash
python -m venv .venv && .venv/Scripts/activate   # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```
- `tests/test_reglas.py`: políticas con un catálogo sintético (conversión, correcciones, quitar,
  lo de siempre, agotados, escalas, redondeo, crédito, corte y ruta).
- `tests/test_api.py`: contrato, 404/422, inyección, fallo del LLM, MLflow caído (LLM falso).
- `tests/test_oraculo_dev.py`: el motor reproduce las 84 respuestas esperadas publicadas a partir
  de la interpretación correcta (se omite si no están los datos, p. ej. en la CI).

## 4. Reproducir la evaluación

Con el producto levantado (MLflow en `localhost:5000`) y la clave en `.env`:
```bash
python eval/generar_casos_propios.py           # regenera eval/casos_propios.jsonl (opcional)
python eval/evaluar.py --modelos anthropic/claude-haiku-5.5 openai/gpt-6-luna
```
- Casos: `datos_publicados/ejemplos/mensajes_dev.jsonl` (84) + `eval/casos_propios.jsonl` (14 propios:
  inyección, conversiones no exactas, docenas, correcciones/quitar en otro mensaje, corte a las
  14:00, agotados, lo de siempre con exclusiones, consultas).
- Calificadores con código, campo por campo: estado, líneas, total, fecha, sustituciones,
  pendientes (motivo + opciones), motivos y "pedido exacto" (todo correcto).
- Cada modelo es un run del experimento `evaluacion-pedidos` con métricas de calidad, latencia
  (p50/p95) y costo (USD reportado por OpenRouter), la tabla por caso y las trazas enlazadas.
- Resumen en `evidencia/comparacion.md`; resultados por caso en `evidencia/haiku/` y `evidencia/luna/`.
- Si su clave de OpenRouter es nueva, agregue `--rpm 18` para modelos de OpenAI (límite de 20 solicitudes/min).
- Prueba de MLflow caído: `evidencia/prueba_mlflow_caido.md` (sonda: `eval/sondear_api.py`). Capturas: `evidencia/capturas/`.

## 5. Estructura

```
src/pedidos/   catalogo.py · esquemas.py · llm.py · reglas.py · servicio.py · observabilidad.py · api.py
tests/         pruebas automatizadas (sin LLM)
eval/          generar_casos_propios.py · casos_propios.jsonl · evaluar.py
evidencia/     comparación y capturas de MLflow
docker/        Dockerfile.api · Dockerfile.mlflow
DECISIONES.md  decisiones, alternativas y justificación (incluida la elección del modelo)
CLAUDE.md      contexto para agentes de programación
```

## 6. Uso de herramientas de IA

Este proyecto se desarrolló con apoyo de **Claude Code** (modelo Claude Opus 5.5), como permite el
enunciado. La IA propuso la arquitectura, escribió el código, las pruebas y la documentación
siguiendo las instrucciones y decisiones del estudiante; el estudiante definió la forma de trabajo,
tomó las decisiones de alcance y de entorno, configuró credenciales y revisó los resultados.
La verificación no depende de confiar en la IA: las 128 pruebas, el oráculo de los 84 casos
publicados y la evaluación en MLflow son evidencia reproducible. Los commits y el PR llevan la
coautoría (`Co-Authored-By: Claude`).
