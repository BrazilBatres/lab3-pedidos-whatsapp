"""Orquestación: LLM (interpreta) -> motor de reglas (decide) -> respuesta, con traza en MLflow."""
from __future__ import annotations

import logging

from .catalogo import Catalogo
from .esquemas import Pendiente, RespuestaPedido, SolicitudPedido
from .llm import Interprete
from .observabilidad import MonitorMLflow, ahora, span
from .reglas import construir_pedido, fecha_entrega, validar_unidades

log = logging.getLogger("pedidos")


class ClienteNoExiste(Exception):
    pass


class Servicio:
    def __init__(self, cat: Catalogo, interprete: Interprete, monitor: MonitorMLflow | None = None):
        self.cat = cat
        self.interprete = interprete
        self.monitor = monitor or MonitorMLflow(uri="")

    def interpretar(self, sol: SolicitudPedido) -> RespuestaPedido:
        cliente = self.cat.clientes.get(sol.cliente_id)
        if cliente is None:
            raise ClienteNoExiste(sol.cliente_id)
        t0 = ahora()
        with span("interpretar_pedido", self.monitor.disponible) as s:
            s.set_inputs(sol.model_dump())
            try:
                res = self.interprete.interpretar(sol.mensajes)
                ext = validar_unidades(res.extraccion, sol.mensajes)
                resp = construir_pedido(self.cat, cliente, sol.fecha_hora, ext)
                attrs = {"modelo": res.modelo, "latencia_llm_s": round(res.latencia_s, 3),
                         "tokens_entrada": res.tokens_entrada, "tokens_salida": res.tokens_salida,
                         "costo_usd": res.costo_usd, "extraccion": res.extraccion.model_dump_json()}
            except Exception as e:  # noqa: BLE001
                # Sin interpretación confiable no se adivina: todo pasa a revisión humana.
                log.error("Fallo del LLM: %s", e)
                resp = self._revision_total(sol, cliente)
                attrs = {"error_llm": str(e)[:500]}
            attrs.update({"cliente_id": sol.cliente_id, "estado": resp.estado,
                          "latencia_total_s": round(ahora() - t0, 3)})
            s.set_attributes(attrs)
            s.set_outputs(resp.model_dump())
        return resp

    def _revision_total(self, sol: SolicitudPedido, cliente) -> RespuestaPedido:
        r = RespuestaPedido(
            cliente_id=cliente.cliente_id, estado="requiere_revision", lineas=[], total=0.0,
            fecha_entrega=fecha_entrega(cliente, sol.fecha_hora).isoformat(), sustituciones=[],
            pendientes=[Pendiente(motivo="producto_ambiguo", texto=" / ".join(sol.mensajes)[:500], opciones=[])],
            motivos_revision=["producto_ambiguo"], mensaje_cliente="",
        )
        r.mensaje_cliente = ("¡Hola! Recibimos su mensaje. Un asesor revisará su pedido y se lo confirmará "
                             "a la brevedad. ¡Gracias!")
        return r
