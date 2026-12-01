"""MLflow como dependencia OPCIONAL: si no responde, la API sigue y /health lo refleja.

- Un hilo vigila MLflow cada pocos segundos con un timeout corto (nunca en la ruta de la solicitud).
- Si cae, se apaga el trazado (las solicitudes no esperan a MLflow); al volver, se reactiva.
- La exportación de trazas es asíncrona (MLFLOW_ENABLE_ASYNC_TRACE_LOGGING).
"""
from __future__ import annotations

import logging
import os
import threading
import time

import httpx

# Deben fijarse antes de importar mlflow.
os.environ.setdefault("MLFLOW_ENABLE_ASYNC_TRACE_LOGGING", "true")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")

import mlflow  # noqa: E402

log = logging.getLogger("pedidos.mlflow")


class MonitorMLflow:
    def __init__(self, uri: str | None = None, experimento: str | None = None, intervalo_s: float = 5.0):
        self.uri = uri if uri is not None else os.getenv("MLFLOW_TRACKING_URI", "")
        self.experimento = experimento or os.getenv("MLFLOW_EXPERIMENTO", "pedidos-whatsapp")
        self.intervalo_s = intervalo_s
        self.disponible = False
        self.motivo = "MLflow no configurado (MLFLOW_TRACKING_URI vacío)" if not self.uri else "sin verificar"
        self._configurado = False
        self._hilo: threading.Thread | None = None
        self._parar = threading.Event()

    def verificar(self) -> bool:
        if not self.uri:
            self._set(False, self.motivo)
            return False
        try:
            r = httpx.get(self.uri.rstrip("/") + "/health", timeout=1.5)
            ok = r.status_code == 200
            self._set(ok, "" if ok else f"MLflow respondió {r.status_code}")
        except Exception as e:  # noqa: BLE001
            self._set(False, f"MLflow no disponible en {self.uri}: {type(e).__name__}")
        return self.disponible

    def _set(self, ok: bool, motivo: str):
        cambio = ok != self.disponible
        self.disponible, self.motivo = ok, motivo
        if ok and not self._configurado:
            try:
                mlflow.set_tracking_uri(self.uri)
                mlflow.set_experiment(self.experimento)
                mlflow.langchain.autolog()
                self._configurado = True
            except Exception as e:  # noqa: BLE001
                self.disponible, self.motivo = False, f"No se pudo configurar MLflow: {type(e).__name__}"
                ok = False
        try:
            (mlflow.tracing.enable if ok else mlflow.tracing.disable)()
        except Exception:  # noqa: BLE001
            pass
        if cambio:
            log.warning("MLflow %s %s", "disponible" if ok else "NO disponible", self.motivo)

    def iniciar(self):
        self.verificar()
        if self.uri and self._hilo is None:
            def bucle():
                while not self._parar.wait(self.intervalo_s):
                    self.verificar()
            self._hilo = threading.Thread(target=bucle, daemon=True, name="monitor-mlflow")
            self._hilo.start()

    def detener(self):
        self._parar.set()


def span(nombre: str, activo: bool):
    """Span de MLflow si está disponible; si no, un contexto vacío (cero espera)."""
    if activo:
        return mlflow.start_span(name=nombre)
    return _SpanNulo()


class _SpanNulo:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def set_inputs(self, *_):
        pass

    def set_outputs(self, *_):
        pass

    def set_attributes(self, *_):
        pass


def ahora() -> float:
    return time.perf_counter()
