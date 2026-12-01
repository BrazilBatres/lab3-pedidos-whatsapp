"""Sonda para la prueba de MLflow caído: /health + un pedido, con latencia.

Uso:  python eval/sondear_api.py "<etiqueta>"   (API en localhost:8000)
Imprime una línea Markdown para evidencia/prueba_mlflow_caido.md.
"""
import sys
import time

import httpx

URL = "http://localhost:8000"
PEDIDO = {"cliente_id": "C001", "fecha_hora": "2026-11-23T15:20",
          "mensajes": ["Buenas, mándeme 2 fardos de kola 600, una caja de aceite", "y 48 latas de energía max"]}

etiqueta = sys.argv[1] if len(sys.argv) > 1 else ""
h = httpx.get(f"{URL}/health", timeout=10).json()
t0 = time.perf_counter()
r = httpx.post(f"{URL}/v1/pedidos/interpretar", json=PEDIDO, timeout=60)
lat = time.perf_counter() - t0
b = r.json()
print(f"| {etiqueta} | {h['estado']} | {h.get('motivo', '')} | {r.status_code} | {b.get('estado')} | "
      f"{b.get('total')} | {lat:.2f} s |")
