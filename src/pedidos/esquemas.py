"""Esquemas: contrato HTTP (Anexo) y salida estructurada que se pide al LLM."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Motivo = Literal[
    "producto_ambiguo", "producto_no_existe", "agotado_sin_sustituto",
    "cantidad_no_convertible", "credito_excedido",
]
Estado = Literal["confirmado", "requiere_revision", "fuera_de_alcance"]


# ---------- Contrato HTTP ----------
class SolicitudPedido(BaseModel):
    model_config = ConfigDict(extra="ignore")

    cliente_id: str = Field(min_length=1, max_length=20)
    fecha_hora: str = Field(description="AAAA-MM-DDTHH:MM, hora de Guatemala")
    mensajes: list[str] = Field(min_length=1, max_length=30)

    @field_validator("cliente_id")
    @classmethod
    def _cliente(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("cliente_id no puede estar vacío")
        return v

    @field_validator("fecha_hora")
    @classmethod
    def _fecha(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%dT%H:%M")
        except (ValueError, TypeError):
            raise ValueError("fecha_hora debe tener el formato AAAA-MM-DDTHH:MM (por ejemplo 2026-11-23T15:20)")
        return v

    @field_validator("mensajes")
    @classmethod
    def _mensajes(cls, v: list[str]) -> list[str]:
        if not any(m.strip() for m in v):
            raise ValueError("mensajes debe contener al menos un mensaje con texto")
        if any(len(m) > 4000 for m in v):
            raise ValueError("cada mensaje debe tener como máximo 4000 caracteres")
        return v


class Linea(BaseModel):
    sku: str
    cantidad: int
    precio_unitario: float
    descuento_pct: float
    subtotal: float


class Sustitucion(BaseModel):
    sku_solicitado: str
    sku_entregado: str
    cantidad: int


class Pendiente(BaseModel):
    motivo: Motivo
    texto: str
    opciones: list[str] = []


class RespuestaPedido(BaseModel):
    cliente_id: str
    estado: Estado
    lineas: list[Linea]
    total: float
    fecha_entrega: str | None
    sustituciones: list[Sustitucion]
    pendientes: list[Pendiente]
    motivos_revision: list[Motivo]
    mensaje_cliente: str


# ---------- Salida estructurada del LLM ----------
# El modelo SOLO interpreta: qué producto(s) del catálogo menciona cada fragmento, qué cantidad
# y en qué unidad. No hay ningún campo de precio, descuento, crédito ni fecha: eso lo decide el código.
class ItemExtraido(BaseModel):
    texto: str = Field(description="Fragmento literal del mensaje que menciona el producto")
    candidatos: list[str] = Field(
        description="SKUs del catálogo a los que puede referirse. Uno si es inequívoco; "
        "varios si es ambiguo (falta marca/presentación); vacío si la distribuidora no lo vende",
    )
    cantidad: float | None = Field(description="Número pedido; null si el cliente no dice cantidad")
    unidad: Literal["venta", "suelta", "docena"] = Field(
        description="venta = fardo/caja/display/quintal o sin unidad; suelta = botellas, latas, "
        "bolsas, sobres, unidades sueltas; docena = docenas",
    )
    accion: Literal["agregar", "corregir", "quitar"] = Field(
        description="agregar = pedido normal; corregir = el cliente reemplaza explícitamente la "
        "cantidad que dijo antes; quitar = pide eliminar el producto",
    )


class Extraccion(BaseModel):
    es_pedido: bool = Field(description="False si el mensaje no contiene un pedido (consulta, saludo, reclamo)")
    usa_pedido_habitual: bool = Field(description="True si pide 'lo de siempre', 'lo mismo de la otra vez' o similar")
    items: list[ItemExtraido] = Field(description="Productos mencionados, en orden de aparición")
