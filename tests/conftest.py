"""Datos sintéticos mínimos (no dependen de los datos publicados ni del LLM)."""
import pandas as pd
import pytest

from pedidos.catalogo import Catalogo
from pedidos.esquemas import Extraccion, ItemExtraido
from pedidos.llm import ResultadoLLM


@pytest.fixture(scope="session")
def datos_dir(tmp_path_factory):
    base = tmp_path_factory.mktemp("datos")
    d = base / "datos"
    d.mkdir()
    pd.DataFrame([
        ("B01", "Kola Norte 600 ml", "Kola", "bebidas", "600 ml", "fardo", 24, 120.0, True, None),
        ("B03", "Kola Norte 3 L", "Kola", "bebidas", "3 L", "fardo", 6, 132.0, False, "B02"),
        ("B02", "Kola Norte 1.5 L", "Kola", "bebidas", "1.5 L", "fardo", 12, 144.0, True, None),
        ("A06", "Aceite Dorado", "Dorado", "abarrotes", "750 ml", "caja", 12, 228.0, True, None),
        ("A07", "Aceite Palma", "Palma", "abarrotes", "750 ml", "caja", 12, 192.0, False, "A06"),
        ("S02", "Galletas Chocolate", "Dulcitas", "snacks", "12", "display", 12, 48.0, False, None),
        ("L03", "Cloro Blancura 1 L", "Blancura", "limpieza", "1 L", "caja", 12, 108.0, True, None),
        ("P01", "Jabón Rosa", "Rosa", "cuidado_personal", "100 g", "caja", 24, 168.0, True, None),
    ], columns=["sku", "nombre", "marca", "categoria", "presentacion", "unidad_venta", "unidades_por_empaque",
                "precio", "disponible", "sustituto_sku"]).to_parquet(d / "productos.parquet")
    pd.DataFrame([("B01", "kola 600")], columns=["sku", "alias"]).to_parquet(d / "sinonimos.parquet")
    pd.DataFrame([("bebidas", 10, 3), ("bebidas", 20, 5), ("abarrotes", 5, 2), ("limpieza", 6, 3)],
                 columns=["categoria", "cantidad_minima", "descuento_pct"]).to_parquet(d / "precios_escala.parquet")
    pd.DataFrame([
        ("C001", "Tienda Uno", "Ana", "Mixco", "lunes,jueves", 8000, 1200),
        ("C002", "Tienda Dos", "Beto", "Mixco", "sábado", 1000, 900),
        ("C003", "Tienda Tres", "Carla", "Mixco", "miércoles", 5000, 0),
    ], columns=["cliente_id", "nombre_tienda", "propietario", "municipio", "dias_visita", "limite_credito",
                "saldo_pendiente"]).to_parquet(d / "clientes.parquet")
    pd.DataFrame([
        ("PED-1", "C001", pd.Timestamp("2026-11-02"), "B01", 2, "entregado"),
        ("PED-2", "C001", pd.Timestamp("2026-11-05"), "A07", 1, "entregado"),
        ("PED-2", "C001", pd.Timestamp("2026-11-05"), "L03", 3, "entregado"),
        ("PED-3", "C001", pd.Timestamp("2026-11-09"), "P01", 9, "cancelado"),
    ], columns=["pedido_id", "cliente_id", "fecha_entrega", "sku", "cantidad", "estado"]).to_parquet(
        d / "historial_pedidos.parquet")
    return base


@pytest.fixture(scope="session")
def cat(datos_dir):
    return Catalogo.cargar(datos_dir)


def item(texto, cands, cantidad=1, unidad="venta", accion="agregar"):
    return ItemExtraido(texto=texto, candidatos=cands, cantidad=cantidad, unidad=unidad, accion=accion)


def ext(*items, habitual=False, es_pedido=True):
    return Extraccion(es_pedido=es_pedido, usa_pedido_habitual=habitual, items=list(items))


class InterpreteFalso:
    """Sustituye al LLM en las pruebas: devuelve una extracción fija o lanza un error."""
    modelos = ["falso"]

    def __init__(self, extraccion=None, error=None):
        self.extraccion, self.error = extraccion, error

    def interpretar(self, mensajes):
        if self.error:
            raise self.error
        return ResultadoLLM(extraccion=self.extraccion, modelo="falso", latencia_s=0.0)
