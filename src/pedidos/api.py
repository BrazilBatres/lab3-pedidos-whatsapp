"""API FastAPI según el Anexo del enunciado (puerto 8000)."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .esquemas import RespuestaPedido, SolicitudPedido
from .servicio import ClienteNoExiste, Servicio

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("pedidos.api")

MENSAJES_422 = {
    "missing": "campo obligatorio faltante",
    "too_short": "no puede estar vacío (se requiere al menos un elemento)",
    "too_long": "excede la longitud máxima permitida",
    "string_type": "debe ser texto",
    "list_type": "debe ser una lista de textos",
    "json_invalid": "el cuerpo no es un JSON válido",
    "model_attributes_type": "el cuerpo debe ser un objeto JSON",
    "dict_type": "el cuerpo debe ser un objeto JSON",
}


def _servicio_por_defecto() -> Servicio:
    from .catalogo import Catalogo
    from .llm import InterpreteLLM
    from .observabilidad import MonitorMLflow

    cat = Catalogo.cargar()
    monitor = MonitorMLflow()
    monitor.iniciar()
    return Servicio(cat, InterpreteLLM(cat), monitor)


def create_app(servicio: Servicio | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.servicio is None:
            try:
                app.state.servicio = _servicio_por_defecto()
            except Exception as e:  # noqa: BLE001 - p. ej. datos no montados
                app.state.error_inicio = f"{type(e).__name__}: {e}"
                log.error("No se pudo iniciar el servicio: %s", app.state.error_inicio)
        yield
        if app.state.servicio is not None:
            app.state.servicio.monitor.detener()

    app = FastAPI(title="NovaDistribuidora · Pedidos por WhatsApp", version="1.0.0", lifespan=lifespan)
    app.state.servicio = servicio
    app.state.error_inicio = None

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, exc: RequestValidationError):
        errores = []
        for e in exc.errors():
            campo = ".".join(str(x) for x in e.get("loc", []) if x != "body") or "body"
            msg = MENSAJES_422.get(e.get("type"), str(e.get("msg", "valor inválido")).removeprefix("Value error, "))
            errores.append({"campo": campo, "motivo": msg})
        detalle = "; ".join(f"{x['campo']}: {x['motivo']}" for x in errores)
        return JSONResponse(status_code=422, content={"detail": f"Solicitud inválida. {detalle}", "errores": errores})

    @app.post("/v1/pedidos/interpretar", response_model=RespuestaPedido)
    def interpretar(sol: SolicitudPedido):
        srv: Servicio | None = app.state.servicio
        if srv is None:
            return JSONResponse(status_code=503, content={"detail": f"Servicio no disponible: {app.state.error_inicio}"})
        try:
            return srv.interpretar(sol)
        except ClienteNoExiste:
            return JSONResponse(status_code=404, content={"detail": f"El cliente '{sol.cliente_id}' no existe"})

    @app.get("/health")
    def health():
        srv: Servicio | None = app.state.servicio
        if srv is None:
            return {"estado": "degradado", "motivo": f"Datos o configuración no disponibles: {app.state.error_inicio}",
                    "dependencias": {"datos": False, "mlflow": False}}
        motivos = []
        if not srv.monitor.disponible:
            motivos.append(srv.monitor.motivo)
        clave = os.getenv("OPENROUTER_API_KEY", "")
        if (not clave or "COLOQUE" in clave) and srv.interprete.__class__.__name__ == "InterpreteLLM":
            motivos.append("OPENROUTER_API_KEY no configurada")
        cuerpo = {"estado": "ok" if not motivos else "degradado",
                  "dependencias": {"datos": True, "mlflow": srv.monitor.disponible},
                  "modelo": getattr(srv.interprete, "modelos", [None])[0]}
        if motivos:
            cuerpo["motivo"] = "; ".join(motivos)
        return cuerpo

    return app


app = create_app()
