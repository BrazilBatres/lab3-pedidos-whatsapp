"""Carga de los datos publicados (catálogo, sinónimos, escalas, clientes, historial).

Los datos NO viven en el repositorio ni en la imagen: se montan en DATOS_DIR.
"""
from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar nombres de días o alias."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    categoria: str
    unidad_venta: str
    unidades_por_empaque: int
    precio: float
    disponible: bool
    sustituto_sku: str | None


@dataclass(frozen=True)
class Cliente:
    cliente_id: str
    nombre_tienda: str
    dias_visita: tuple[int, ...]  # 0 = lunes … 6 = domingo
    limite_credito: float
    saldo_pendiente: float


DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}


@dataclass
class Catalogo:
    productos: dict[str, Producto]
    sinonimos: dict[str, list[str]]  # sku -> alias
    escalas: dict[str, list[tuple[int, int]]]  # categoria -> [(minimo, pct)]
    clientes: dict[str, Cliente]
    habitual: dict[str, list[tuple[str, int]]] = field(default_factory=dict)  # cliente -> líneas

    @classmethod
    def cargar(cls, directorio: str | Path | None = None) -> "Catalogo":
        base = Path(directorio or os.getenv("DATOS_DIR", "datos_publicados"))
        d = base / "datos"
        prod = pd.read_parquet(d / "productos.parquet")
        sin = pd.read_parquet(d / "sinonimos.parquet")
        esc = pd.read_parquet(d / "precios_escala.parquet")
        cli = pd.read_parquet(d / "clientes.parquet")
        his = pd.read_parquet(d / "historial_pedidos.parquet")

        productos = {
            r.sku: Producto(
                sku=r.sku, nombre=r.nombre, categoria=r.categoria, unidad_venta=r.unidad_venta,
                unidades_por_empaque=int(r.unidades_por_empaque), precio=float(r.precio),
                disponible=bool(r.disponible),
                sustituto_sku=(r.sustituto_sku if isinstance(r.sustituto_sku, str) and r.sustituto_sku else None),
            )
            for r in prod.itertuples()
        }
        sinonimos: dict[str, list[str]] = {}
        for r in sin.itertuples():
            sinonimos.setdefault(r.sku, []).append(r.alias)
        escalas: dict[str, list[tuple[int, int]]] = {}
        for r in esc.itertuples():
            escalas.setdefault(r.categoria, []).append((int(r.cantidad_minima), int(r.descuento_pct)))
        clientes = {
            r.cliente_id: Cliente(
                cliente_id=r.cliente_id, nombre_tienda=r.nombre_tienda,
                dias_visita=tuple(sorted(DIAS[normalizar(x)] for x in str(r.dias_visita).split(",") if x.strip())),
                limite_credito=float(r.limite_credito), saldo_pendiente=float(r.saldo_pendiente),
            )
            for r in cli.itertuples()
        }
        return cls(productos, sinonimos, escalas, clientes, ultimo_entregado(his))


def ultimo_entregado(his: pd.DataFrame) -> dict[str, list[tuple[str, int]]]:
    """Líneas del último pedido con estado `entregado` de cada cliente (política §3)."""
    ent = his[his["estado"] == "entregado"]
    res: dict[str, list[tuple[str, int]]] = {}
    for cid, g in ent.groupby("cliente_id"):
        ultima = g["fecha_entrega"].max()
        ped = g[g["fecha_entrega"] == ultima]
        pid = sorted(ped["pedido_id"].unique())[-1]  # desempate por id, si dos pedidos comparten fecha
        res[cid] = [(r.sku, int(r.cantidad)) for r in ped[ped["pedido_id"] == pid].itertuples()]
    return res
