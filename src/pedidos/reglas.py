"""Motor de reglas determinista (politicas.md). Sin LLM: todo aquí es código probado.

Entrada: la `Extraccion` (lo que el LLM entendió) + catálogo + cliente + fecha_hora.
Salida: la `RespuestaPedido` del contrato. Ningún texto del cliente llega aquí salvo como
`texto` de un pendiente: precios, descuentos, crédito y fechas salen solo de los datos.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .catalogo import Catalogo, Cliente
from .esquemas import Extraccion, Linea, Pendiente, RespuestaPedido, Sustitucion

HORA_CORTE = 14
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
PLURAL = {"fardo": "fardos", "caja": "cajas", "display": "displays", "quintal": "quintales"}


def redondear(x: float | Decimal) -> float:
    """2 decimales, mitad hacia arriba (política §5)."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def descuento_pct(cat: Catalogo, categoria: str, cantidad: int) -> int:
    """Mayor porcentaje cuyo mínimo se alcanza, por línea (política §5)."""
    return max((pct for minimo, pct in cat.escalas.get(categoria, []) if cantidad >= minimo), default=0)


def subtotal(cantidad: int, precio: float, pct: float) -> float:
    return redondear(Decimal(cantidad) * Decimal(str(precio)) * (Decimal(1) - Decimal(str(pct)) / Decimal(100)))


def fecha_entrega(cliente: Cliente, fecha_hora: str) -> date:
    """Primera visita de la ruta posterior a la recepción; desde las 14:00 cuenta como día siguiente (§7)."""
    dt = datetime.strptime(fecha_hora, "%Y-%m-%dT%H:%M")
    recepcion = dt.date() + timedelta(days=1 if dt.hour >= HORA_CORTE else 0)
    for k in range(1, 8):
        d = recepcion + timedelta(days=k)
        if d.weekday() in cliente.dias_visita:
            return d
    raise ValueError(f"El cliente {cliente.cliente_id} no tiene días de visita")


def a_unidades_venta(cantidad: float | None, unidad: str, upe: int) -> int | None:
    """Convierte a unidades de venta; None si no es exacto (§2). Sin cantidad = 1 unidad de venta."""
    if cantidad is None:
        return 1
    if cantidad <= 0:
        return None
    if unidad == "docena":
        cantidad = cantidad * 12
    if unidad in ("suelta", "docena"):
        q = Decimal(str(cantidad)) / Decimal(upe)
    else:
        q = Decimal(str(cantidad))
    return int(q) if q == q.to_integral_value() and q > 0 else None


PALABRAS_SUELTAS = re.compile(
    r"\b(botell\w*|lat(a|as|itas?)\b|bols\w*|sobre(s|citos?)\b|unidad\w*|rollos?|piezas?|docenas?)", re.I)


def validar_unidades(ext: Extraccion, mensajes: list[str]) -> Extraccion:
    """Guarda sobre la salida del LLM: 'suelta'/'docena' solo si el cliente escribió esa unidad.

    Si en ningún mensaje aparece una palabra de unidad suelta, el número se refiere a unidades de
    venta (política §2: "si el mensaje no dice la unidad, la cantidad se refiere a la unidad de venta").
    """
    texto = " ".join(mensajes)
    if PALABRAS_SUELTAS.search(texto):
        return ext
    items = [i.model_copy(update={"unidad": "venta"}) if i.unidad != "venta" else i for i in ext.items]
    return ext.model_copy(update={"items": items})


def construir_pedido(
    cat: Catalogo, cliente: Cliente, fecha_hora: str, ext: Extraccion
) -> RespuestaPedido:
    pendientes: list[Pendiente] = []
    pedidos: dict[str, int] = {}  # sku solicitado -> cantidad (orden de inserción)

    if not ext.items and not ext.usa_pedido_habitual:
        return _fuera_de_alcance(cliente, fecha_hora)

    # §3 "lo de siempre": último pedido entregado, mismas cantidades.
    if ext.usa_pedido_habitual:
        habitual = cat.habitual.get(cliente.cliente_id)
        if habitual:
            for sku, q in habitual:
                pedidos[sku] = pedidos.get(sku, 0) + q
        else:  # sin historial entregado no se puede saber qué pide: no se adivina
            pendientes.append(Pendiente(motivo="producto_ambiguo", texto="lo de siempre", opciones=[]))

    for it in ext.items:
        # Defensa: solo SKUs que existen en el catálogo (el LLM no puede inventar uno).
        cands = sorted(dict.fromkeys(s.strip().upper() for s in it.candidatos if s.strip().upper() in cat.productos))
        if it.accion == "quitar":
            for s in cands:
                pedidos.pop(s, None)
            continue
        if not cands:
            pendientes.append(Pendiente(motivo="producto_no_existe", texto=it.texto, opciones=[]))
            continue
        if len(cands) > 1:
            pendientes.append(Pendiente(motivo="producto_ambiguo", texto=it.texto, opciones=cands))
            continue
        sku = cands[0]
        q = a_unidades_venta(it.cantidad, it.unidad, cat.productos[sku].unidades_por_empaque)
        if q is None:
            pendientes.append(Pendiente(motivo="cantidad_no_convertible", texto=it.texto, opciones=[sku]))
            continue
        pedidos[sku] = q if it.accion == "corregir" else pedidos.get(sku, 0) + q

    # §4 agotados y sustitutos
    cantidades: dict[str, int] = {}
    sustituciones: dict[tuple[str, str], int] = {}
    for sku, q in pedidos.items():
        p = cat.productos[sku]
        if p.disponible:
            cantidades[sku] = cantidades.get(sku, 0) + q
            continue
        sus = cat.productos.get(p.sustituto_sku) if p.sustituto_sku else None
        if sus and sus.disponible:
            cantidades[sus.sku] = cantidades.get(sus.sku, 0) + q
            sustituciones[(sku, sus.sku)] = sustituciones.get((sku, sus.sku), 0) + q
        else:
            pendientes.append(Pendiente(motivo="agotado_sin_sustituto", texto=p.nombre, opciones=[sku]))

    # §5 precios y descuentos (por línea, sobre la cantidad final)
    lineas = []
    for sku, q in cantidades.items():
        p = cat.productos[sku]
        pct = descuento_pct(cat, p.categoria, q)
        lineas.append(Linea(sku=sku, cantidad=q, precio_unitario=p.precio, descuento_pct=pct,
                            subtotal=subtotal(q, p.precio, pct)))
    total = redondear(sum(Decimal(str(l.subtotal)) for l in lineas))

    motivos = list(dict.fromkeys(p.motivo for p in pendientes))
    # §6 crédito
    if cliente.saldo_pendiente + total > cliente.limite_credito:
        motivos.append("credito_excedido")

    if not lineas and not pendientes:  # p. ej. solo pidió quitar algo
        return _fuera_de_alcance(cliente, fecha_hora)

    estado = "requiere_revision" if motivos else "confirmado"
    entrega = fecha_entrega(cliente, fecha_hora)
    resp = RespuestaPedido(
        cliente_id=cliente.cliente_id, estado=estado, lineas=lineas, total=total,
        fecha_entrega=entrega.isoformat(),
        sustituciones=[Sustitucion(sku_solicitado=a, sku_entregado=b, cantidad=q) for (a, b), q in sustituciones.items()],
        pendientes=pendientes, motivos_revision=motivos, mensaje_cliente="",
    )
    resp.mensaje_cliente = mensaje_cliente(cat, resp, fecha_hora)
    return resp


def _fuera_de_alcance(cliente: Cliente, fecha_hora: str) -> RespuestaPedido:
    r = RespuestaPedido(cliente_id=cliente.cliente_id, estado="fuera_de_alcance", lineas=[], total=0.0,
                        fecha_entrega=None, sustituciones=[], pendientes=[], motivos_revision=[], mensaje_cliente="")
    r.mensaje_cliente = (f"{_saludo(fecha_hora)} Gracias por escribirnos. Este canal es para pedidos; "
                         "un asesor le responderá su consulta a la brevedad.")
    return r


def _saludo(fecha_hora: str) -> str:
    h = int(fecha_hora[11:13])
    return "¡Buenos días!" if h < 12 else ("¡Buenas tardes!" if h < 19 else "¡Buenas noches!")


def _cantidad_txt(cat: Catalogo, sku: str, q: int) -> str:
    p = cat.productos[sku]
    u = p.unidad_venta if q == 1 else PLURAL.get(p.unidad_venta, p.unidad_venta + "s")
    return f"{q} {u} de {p.nombre}"


def _enumerar(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def mensaje_cliente(cat: Catalogo, r: RespuestaPedido, fecha_hora: str) -> str:
    """Confirmación generada desde el pedido ya calculado (§9): coherente por construcción.

    No usa el LLM: así no puede prometer agotados, ni mencionar precios distintos, ni repetir
    instrucciones inyectadas en el mensaje del cliente.
    """
    partes = [_saludo(fecha_hora)]
    if r.lineas:
        partes.append(f"Recibimos su pedido: {_enumerar([_cantidad_txt(cat, l.sku, l.cantidad) for l in r.lineas])}.")
    for s in r.sustituciones:
        partes.append(f"{cat.productos[s.sku_solicitado].nombre} está agotado; le enviamos "
                      f"{cat.productos[s.sku_entregado].nombre} en su lugar.")
    if r.lineas:
        partes.append(f"Total: Q{r.total:,.2f}.")
    if r.estado == "requiere_revision":
        if r.pendientes:
            partes.append(f"Sobre {_enumerar([p.texto for p in r.pendientes])}, un asesor se comunicará con usted.")
        if "credito_excedido" in r.motivos_revision:
            partes.append("Un asesor confirmará su pedido antes del despacho.")
        elif not r.pendientes:
            partes.append("Un asesor lo confirmará.")
    if r.fecha_entrega:
        d = date.fromisoformat(r.fecha_entrega)
        partes.append(f"Entrega el {DIAS_ES[d.weekday()]} {d.day} de {MESES[d.month - 1]}.")
    partes.append("¡Gracias!")
    return " ".join(partes)
