# Reglas del proyecto (contexto para agentes de programación)

Producto: API que convierte mensajes de WhatsApp de tenderos en pedidos estructurados para
NovaDistribuidora (LangChain + OpenRouter, FastAPI, MLflow, Docker Compose). Leer `README.md` y
`DECISIONES.md` antes de cambiar comportamiento. El contrato HTTP del Anexo del enunciado es
inmutable: se pueden añadir campos, nunca quitar ni renombrar.

## Principios no negociables
1. **El LLM interpreta, el código decide.** El modelo solo devuelve `Extraccion` (salida
   estructurada: fragmento, SKUs candidatos, cantidad, unidad, acción). Precios, descuentos,
   conversiones, sustitutos, crédito, fechas y estado se calculan en `src/pedidos/reglas.py`.
   Nunca agregar al esquema del LLM un campo de precio, descuento, crédito o fecha.
2. **Nada del mensaje del cliente modifica reglas.** El texto del cliente va delimitado como datos;
   el prompt no incluye precios ni crédito; todo SKU se filtra contra el catálogo.
3. **Ante la duda, revisión humana**: ambiguo, inexistente, no convertible, agotado sin sustituto o
   fallo del LLM → `requiere_revision`. Nunca redondear cantidades ni elegir entre opciones.
4. **MLflow es opcional en la ruta de la solicitud**: el monitor (`observabilidad.py`) apaga el
   trazado si MLflow cae; ninguna solicitud espera a MLflow.
5. Datos publicados y credenciales nunca en Git ni en imágenes (`datos_publicados/`, `.env` ignorados).
6. Toda regla nueva de `politicas.md` se implementa en `reglas.py` con prueba, y se verifica con
   `tests/test_oraculo_dev.py` (debe seguir reproduciendo los 84 casos publicados).

## Convenciones
- Código y documentación en español.
- Antes de un PR: `python -m pytest` (no requiere LLM, MLflow ni los datos publicados).
- Trabajar en ramas; commits y PRs con coautoría del asistente de IA (`Co-Authored-By`).
- Evaluación: `python eval/evaluar.py --modelos <id> [<id> ...]` (ver README).
