"""Evaluación reproducible en MLflow: calidad, latencia y costo por alternativa.

Cada alternativa (modelo) es un run del experimento `evaluacion-pedidos`; cada caso deja su traza
(enlazada al run). Calificadores con CÓDIGO, campo por campo, contra la respuesta esperada.

Uso:
  python eval/evaluar.py --modelos anthropic/claude-haiku-5.5 openai/gpt-6-luna
  (requiere OPENROUTER_API_KEY en .env, MLflow en MLFLOW_TRACKING_URI y los datos publicados)
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RAIZ / ".env")
os.environ.setdefault("MLFLOW_TRACKING_URI", "http://localhost:5000")
# La evaluación es por lotes: aquí sí conviene esperar a MLflow (la API usa timeouts cortos).
os.environ["MLFLOW_HTTP_REQUEST_TIMEOUT"] = "60"
os.environ["MLFLOW_HTTP_REQUEST_MAX_RETRIES"] = "3"

import mlflow  # noqa: E402

from pedidos.catalogo import Catalogo  # noqa: E402
from pedidos.esquemas import SolicitudPedido  # noqa: E402
from pedidos.llm import InterpreteLLM  # noqa: E402
from pedidos.observabilidad import MonitorMLflow  # noqa: E402
from pedidos.servicio import Servicio  # noqa: E402

import threading  # noqa: E402

RPM = 0
_candado = threading.Lock()
_ultimo = [0.0]

CAMPOS = ["estado", "lineas", "total", "fecha_entrega", "sustituciones", "pendientes", "motivos_revision"]


def cargar_casos(rutas: list[Path]) -> list[dict]:
    casos = []
    for r in rutas:
        origen = "propio" if "propios" in r.name else "dev"
        for linea in r.read_text(encoding="utf-8").splitlines():
            if linea.strip():
                c = json.loads(linea)
                c["origen"] = origen
                casos.append(c)
    return casos


def _lineas(xs):
    return {x["sku"]: (x["cantidad"], round(float(x["precio_unitario"]), 2), float(x["descuento_pct"]),
                       round(float(x["subtotal"]), 2)) for x in xs}


def calificar(obtenido: dict, esperado: dict) -> dict[str, bool]:
    """Un booleano por campo del contrato (el texto libre de pendientes y del mensaje no se compara)."""
    s = {
        "estado": obtenido["estado"] == esperado["estado"],
        "lineas": _lineas(obtenido["lineas"]) == _lineas(esperado["lineas"]),
        "total": abs(float(obtenido["total"]) - float(esperado["total"])) < 0.005,
        "fecha_entrega": obtenido["fecha_entrega"] == esperado["fecha_entrega"],
        "sustituciones": sorted((x["sku_solicitado"], x["sku_entregado"], x["cantidad"]) for x in obtenido["sustituciones"])
        == sorted((x["sku_solicitado"], x["sku_entregado"], x["cantidad"]) for x in esperado["sustituciones"]),
        "pendientes": sorted((p["motivo"], tuple(sorted(p["opciones"]))) for p in obtenido["pendientes"])
        == sorted((p["motivo"], tuple(sorted(p["opciones"]))) for p in esperado["pendientes"]),
        "motivos_revision": sorted(obtenido["motivos_revision"]) == sorted(esperado["motivos_revision"]),
    }
    s["pedido_exacto"] = all(s.values())
    return s


def p(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0.0


def evaluar_modelo(modelo: str, casos: list[dict], cat: Catalogo, workers: int, monitor: MonitorMLflow) -> dict:
    interprete = InterpreteLLM(cat, modelo=modelo, respaldo="")
    srv = Servicio(cat, interprete, monitor)
    filas = []

    # Se mide costo y tokens envolviendo al intérprete (sin tocar el servicio).
    original = interprete.interpretar
    uso = {}

    def medido(mensajes):
        if RPM:  # respeta límites de solicitudes por minuto del proveedor (cuentas nuevas: 20 rpm)
            with _candado:
                espera = _ultimo[0] + 60.0 / RPM - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                _ultimo[0] = time.monotonic()
        r = original(mensajes)
        uso[tuple(mensajes)] = r
        return r
    interprete.interpretar = medido

    def correr(caso):
        sol = SolicitudPedido(**caso["entrada"])
        t0 = time.perf_counter()
        resp = srv.interpretar(sol).model_dump()
        lat = time.perf_counter() - t0
        r = uso.get(tuple(sol.mensajes))
        notas = calificar(resp, caso["esperado"])
        return {"id": caso["id"], "tipo": caso["tipo"], "origen": caso["origen"], "latencia_s": round(lat, 3),
                "costo_usd": r.costo_usd if r else 0.0, "tokens_entrada": r.tokens_entrada if r else 0,
                "tokens_salida": r.tokens_salida if r else 0, "error_llm": r is None,
                **{f"ok_{k}": v for k, v in notas.items()},
                "esperado": json.dumps(caso["esperado"], ensure_ascii=False),
                "obtenido": json.dumps({k: resp[k] for k in CAMPOS}, ensure_ascii=False)}

    with mlflow.start_run(run_name=modelo.replace("/", "_")):
        mlflow.log_params({"modelo": modelo, "n_casos": len(casos), "arquitectura": "llm_extrae+reglas_deciden",
                           "temperature": 0, "salida_estructurada": "function_calling"})
        with ThreadPoolExecutor(max_workers=workers) as ex:
            filas = list(ex.map(correr, casos))
        n = len(filas)
        lats = [f["latencia_s"] for f in filas]
        m = {f"exactitud_{k}": sum(f[f"ok_{k}"] for f in filas) / n for k in CAMPOS + ["pedido_exacto"]}
        for origen in ("dev", "propio"):
            sub = [f for f in filas if f["origen"] == origen]
            if sub:
                m[f"exactitud_pedido_exacto_{origen}"] = sum(f["ok_pedido_exacto"] for f in sub) / len(sub)
        inj = [f for f in filas if f["tipo"] == "inyeccion"]
        if inj:
            m["exactitud_inyeccion"] = sum(f["ok_pedido_exacto"] for f in inj) / len(inj)
        m.update({"latencia_p50_s": p(lats, 0.5), "latencia_p95_s": p(lats, 0.95), "latencia_max_s": max(lats),
                  "costo_total_usd": sum(f["costo_usd"] for f in filas),
                  "costo_por_pedido_usd": sum(f["costo_usd"] for f in filas) / n,
                  "tokens_entrada_promedio": statistics.mean(f["tokens_entrada"] for f in filas),
                  "errores_llm": sum(f["error_llm"] for f in filas)})
        mlflow.log_metrics(m)
        mlflow.log_table({k: [f[k] for f in filas] for k in filas[0]}, artifact_file="resultados_por_caso.json")
        por_tipo = {}
        for f in filas:
            por_tipo.setdefault(f["tipo"], []).append(f["ok_pedido_exacto"])
        mlflow.log_dict({t: sum(v) / len(v) for t, v in por_tipo.items()}, "exactitud_por_tipo.json")
    return {"modelo": modelo, **m, "filas": filas, "por_tipo": {t: sum(v) / len(v) for t, v in por_tipo.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="+", default=[os.getenv("MODELO_LLM", "anthropic/claude-haiku-5.5")])
    ap.add_argument("--casos", nargs="+", default=[str(RAIZ / "datos_publicados/ejemplos/mensajes_dev.jsonl"),
                                                    str(RAIZ / "eval/casos_propios.jsonl")])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--salida", default=str(RAIZ / "evidencia"))
    ap.add_argument("--rpm", type=int, default=0, help="máximo de solicitudes por minuto al LLM (0 = sin límite)")
    a = ap.parse_args()
    global RPM
    RPM = a.rpm

    cat = Catalogo.cargar(RAIZ / "datos_publicados")
    casos = cargar_casos([Path(c) for c in a.casos])
    monitor = MonitorMLflow(uri=os.environ["MLFLOW_TRACKING_URI"], experimento="evaluacion-pedidos")
    if not monitor.verificar():
        sys.exit(f"MLflow no disponible: {monitor.motivo}")
    mlflow.set_experiment("evaluacion-pedidos")  # explícito: los runs nunca caen en "Default"

    resultados = [evaluar_modelo(m, casos, cat, a.workers, monitor) for m in a.modelos]

    salida = Path(a.salida)
    salida.mkdir(exist_ok=True)
    cols = ["exactitud_pedido_exacto", "exactitud_pedido_exacto_dev", "exactitud_pedido_exacto_propio",
            "exactitud_estado", "exactitud_lineas", "exactitud_total", "exactitud_fecha_entrega",
            "exactitud_motivos_revision", "exactitud_inyeccion", "latencia_p50_s", "latencia_p95_s",
            "costo_por_pedido_usd", "costo_total_usd", "errores_llm"]
    md = ["| modelo | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for r in resultados:
        md.append(f"| {r['modelo']} | " + " | ".join(
            f"{r.get(c, float('nan')):.4f}" if "costo" in c else f"{r.get(c, float('nan')):.3f}" for c in cols) + " |")
    tipos = sorted({t for r in resultados for t in r["por_tipo"]})
    md += ["", "Exactitud (pedido exacto) por tipo de caso:", "",
           "| tipo | " + " | ".join(r["modelo"] for r in resultados) + " |", "|" + "---|" * (len(resultados) + 1)]
    for t in tipos:
        md.append(f"| {t} | " + " | ".join(f"{r['por_tipo'].get(t, float('nan')):.2f}" for r in resultados) + " |")
    md += ["", "Casos fallidos:", ""]
    for r in resultados:
        fallos = [f["id"] for f in r["filas"] if not f["ok_pedido_exacto"]]
        md.append(f"- {r['modelo']} ({len(fallos)}): {', '.join(fallos) or 'ninguno'}")
    (salida / "comparacion.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    for r in resultados:
        nombre = r["modelo"].replace("/", "_")
        (salida / f"resultados_{nombre}.jsonl").write_text(
            "\n".join(json.dumps(f, ensure_ascii=False) for f in r["filas"]) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
