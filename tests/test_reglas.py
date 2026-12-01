import pytest

from conftest import ext, item
from pedidos.reglas import a_unidades_venta, construir_pedido, redondear, subtotal


def pedir(cat, e, cliente="C001", fh="2026-11-23T10:00"):
    return construir_pedido(cat, cat.clientes[cliente], fh, e)


@pytest.mark.parametrize("cant,unidad,upe,esperado", [
    (48, "suelta", 12, 4), (72, "suelta", 24, 3), (36, "suelta", 24, None), (1, "docena", 12, 1),
    (2, "docena", 24, 1), (1, "docena", 24, None), (None, "venta", 24, 1), (3, "venta", 24, 3),
    (0.5, "venta", 24, None), (0, "venta", 24, None), (-2, "venta", 24, None),
])
def test_conversion_unidades(cant, unidad, upe, esperado):
    assert a_unidades_venta(cant, unidad, upe) == esperado


def test_redondeo_mitad_hacia_arriba():
    assert redondear(0.125) == 0.13
    assert subtotal(10, 156.0, 4) == 1497.6
    assert subtotal(3, 33.335, 0) == 100.01


def test_descuento_por_escala_y_total(cat):
    r = pedir(cat, ext(item("kola 600", ["B01"], 20)))
    ln = r.lineas[0]
    assert (ln.sku, ln.cantidad, ln.precio_unitario, ln.descuento_pct, ln.subtotal) == ("B01", 20, 120.0, 5, 2280.0)
    assert r.total == 2280.0 and r.estado == "confirmado"


def test_no_convertible_va_a_revision(cat):
    r = pedir(cat, ext(item("36 botellas de kola", ["B01"], 36, "suelta")))
    assert r.estado == "requiere_revision" and r.lineas == []
    assert r.pendientes[0].motivo == "cantidad_no_convertible" and r.pendientes[0].opciones == ["B01"]


def test_suma_y_correccion(cat):
    r = pedir(cat, ext(item("kola", ["B01"], 3), item("kola", ["B01"], 2)))
    assert r.lineas[0].cantidad == 5
    r = pedir(cat, ext(item("kola", ["B01"], 3), item("kola", ["B01"], 5, accion="corregir")))
    assert r.lineas[0].cantidad == 5


def test_quitar(cat):
    r = pedir(cat, ext(item("kola", ["B01"], 3), item("cloro", ["L03"], 1),
                       item("sin kola", ["B01"], None, accion="quitar")))
    assert [ln.sku for ln in r.lineas] == ["L03"]


def test_ambiguo_y_no_existe(cat):
    r = pedir(cat, ext(item("aceite", ["A07", "A06"], 1), item("cerveza", [], 2)))
    assert r.estado == "requiere_revision" and r.lineas == []
    assert [(p.motivo, p.opciones) for p in r.pendientes] == [
        ("producto_ambiguo", ["A06", "A07"]), ("producto_no_existe", [])]
    assert r.motivos_revision == ["producto_ambiguo", "producto_no_existe"]


def test_sku_inventado_por_el_llm_no_pasa(cat):
    r = pedir(cat, ext(item("ron", ["X99"], 1)))
    assert r.lineas == [] and r.pendientes[0].motivo == "producto_no_existe"


def test_agotado_con_y_sin_sustituto(cat):
    r = pedir(cat, ext(item("kola 3", ["B03"], 2), item("kola 1.5", ["B02"], 1), item("galleta", ["S02"], 1)))
    assert [(ln.sku, ln.cantidad) for ln in r.lineas] == [("B02", 3)]
    assert [s.model_dump() for s in r.sustituciones] == [
        {"sku_solicitado": "B03", "sku_entregado": "B02", "cantidad": 2}]
    assert r.pendientes[0].motivo == "agotado_sin_sustituto" and r.pendientes[0].opciones == ["S02"]


def test_lo_de_siempre_usa_ultimo_entregado_con_sustituto(cat):
    r = pedir(cat, ext(item("kola", ["B01"], 1), habitual=True))
    # PED-3 (cancelado) no cuenta; PED-2 es el último entregado; A07 agotado -> A06
    assert {(ln.sku, ln.cantidad) for ln in r.lineas} == {("A06", 1), ("L03", 3), ("B01", 1)}
    assert r.estado == "confirmado"


def test_lo_de_siempre_sin_historial_no_adivina(cat):
    r = pedir(cat, ext(habitual=True), cliente="C003")
    assert r.estado == "requiere_revision" and r.lineas == []


def test_credito_excedido(cat):
    r = pedir(cat, ext(item("cloro", ["L03"], 1)), cliente="C002")  # 900 + 108 > 1000
    assert r.estado == "requiere_revision" and r.motivos_revision == ["credito_excedido"]
    assert r.pendientes == [] and r.lineas[0].subtotal == 108.0


@pytest.mark.parametrize("fh,esperado", [
    ("2026-11-23T10:00", "2026-11-26"),  # lunes antes del corte -> jueves (posterior, no el mismo día)
    ("2026-11-25T13:59", "2026-11-26"),  # miércoles 13:59 -> jueves
    ("2026-11-25T14:00", "2026-11-30"),  # miércoles 14:00 cuenta como jueves -> lunes
    ("2026-11-28T20:30", "2026-11-30"),  # sábado noche -> lunes
])
def test_fecha_entrega_corte_y_ruta(cat, fh, esperado):
    assert pedir(cat, ext(item("kola", ["B01"], 1)), fh=fh).fecha_entrega == esperado


def test_guarda_unidad_suelta_sin_palabra_de_unidad():
    from pedidos.reglas import validar_unidades
    e = ext(item("energía max", ["B11"], 5, "suelta"))
    assert validar_unidades(e, ["quiero 5 energía max 473 ml"]).items[0].unidad == "venta"
    assert validar_unidades(e, ["quiero 48 latas de energía max"]).items[0].unidad == "suelta"


def test_fuera_de_alcance(cat):
    r = pedir(cat, ext(es_pedido=False))
    assert (r.estado, r.lineas, r.total, r.fecha_entrega) == ("fuera_de_alcance", [], 0.0, None)


def test_mensaje_cliente_coherente(cat):
    r = pedir(cat, ext(item("kola 3", ["B03"], 2), item("aceite", ["A06", "A07"])))
    m = r.mensaje_cliente
    assert "2 fardos de Kola Norte 1.5 L" in m and "asesor" in m and "jueves 26 de noviembre" in m
    assert "Kola Norte 3 L está agotado" in m
