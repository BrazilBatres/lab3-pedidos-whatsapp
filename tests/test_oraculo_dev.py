"""Valida el motor de reglas contra las respuestas esperadas de mensajes_dev.jsonl.

Se alimenta al motor una extracción "perfecta" derivada de la respuesta esperada, así se prueba
el cálculo (precios, descuentos, total, crédito, fecha, estado) sin depender del LLM.
Se omite si los datos publicados no están (por ejemplo, en la CI).
"""
import json
from pathlib import Path

import pytest

from pedidos.catalogo import Catalogo
from pedidos.esquemas import Extraccion, ItemExtraido
from pedidos.reglas import construir_pedido

DATOS = Path("datos_publicados")
pytestmark = pytest.mark.skipif(not (DATOS / "datos").exists(), reason="datos publicados no disponibles")


def _casos():
    if not (DATOS / "ejemplos" / "mensajes_dev.jsonl").exists():
        return []
    return [json.loads(l) for l in (DATOS / "ejemplos" / "mensajes_dev.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.fixture(scope="module")
def cat():
    return Catalogo.cargar(DATOS)


def extraccion_ideal(cat, esp):
    """Reconstruye lo que el LLM debería extraer: líneas pedidas (antes de sustituir) + pendientes."""
    if esp["estado"] == "fuera_de_alcance":
        return Extraccion(es_pedido=False, usa_pedido_habitual=False, items=[])
    items = []
    sustituidas = {}
    for s in esp["sustituciones"]:
        sustituidas.setdefault(s["sku_entregado"], []).append(s)
    for l in esp["lineas"]:
        q = l["cantidad"]
        for s in sustituidas.get(l["sku"], []):
            items.append(ItemExtraido(texto=s["sku_solicitado"], candidatos=[s["sku_solicitado"]], cantidad=s["cantidad"], unidad="venta", accion="agregar"))
            q -= s["cantidad"]
        if q:
            items.append(ItemExtraido(texto=l["sku"], candidatos=[l["sku"]], cantidad=q, unidad="venta", accion="agregar"))
    for p in esp["pendientes"]:
        if p["motivo"] == "agotado_sin_sustituto":
            items.append(ItemExtraido(texto=p["texto"], candidatos=p["opciones"], cantidad=1, unidad="venta", accion="agregar"))
        elif p["motivo"] == "cantidad_no_convertible":
            items.append(ItemExtraido(texto=p["texto"], candidatos=p["opciones"], cantidad=0.5, unidad="venta", accion="agregar"))
        else:
            items.append(ItemExtraido(texto=p["texto"], candidatos=p["opciones"], cantidad=1, unidad="venta", accion="agregar"))
    return Extraccion(es_pedido=True, usa_pedido_habitual=False, items=items)


@pytest.mark.parametrize("caso", _casos(), ids=lambda c: c["id"])
def test_motor_reproduce_esperado(cat, caso):
    e = caso["entrada"]
    esp = caso["esperado"]
    r = construir_pedido(cat, cat.clientes[e["cliente_id"]], e["fecha_hora"], extraccion_ideal(cat, esp))
    assert r.estado == esp["estado"]
    assert r.fecha_entrega == esp["fecha_entrega"]
    assert r.total == pytest.approx(esp["total"], abs=0.005)
    assert sorted(r.motivos_revision) == sorted(esp["motivos_revision"])
    got = {l.sku: (l.cantidad, l.descuento_pct, l.subtotal) for l in r.lineas}
    exp = {l["sku"]: (l["cantidad"], l["descuento_pct"], l["subtotal"]) for l in esp["lineas"]}
    assert got == exp
