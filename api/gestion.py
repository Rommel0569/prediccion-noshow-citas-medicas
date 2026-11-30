"""Rutas de análisis y administración: indicadores, calidad del modelo, canales, configuración y establecimientos."""
import base64
import copy
import io
import json

import joblib
import pandas as pd
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from noshow import NOMBRES_LEGIBLES, parametros
from noshow.config import RAIZ, cargar_config
from noshow.contacto import almacen
from noshow.datos import estandarizar, verificar_columnas
from noshow.impacto import escenarios
from noshow.modelo import recalibrar

from . import nucleo
from .operacion import leer_csv

rutas = APIRouter()


def _json(nombre):
    ruta = RAIZ / "modelos" / nombre
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


# ------------------------------------------------------------------ análisis
@rutas.get("/indicadores")
def indicadores():
    ev = _json("evaluacion.json")
    if not ev:
        raise HTTPException(404, "Falta el archivo de evaluación. Ejecute: python evaluar.py")
    info = nucleo.sistema().info
    return {"estrategias": ev["estrategias_prueba"], "muestras": ev["muestras_100"], "piloto": ev["piloto"],
            "efecto": info.get("efecto_recordatorio"),
            "escenarios": nucleo.registros(escenarios(info["tasa_global_entrenamiento"]))}


@rutas.get("/modelo")
def modelo():
    info = nucleo.sistema().info
    segmentacion, pruebas = _json("experimento_segmentacion.json"), _json("pruebas_casos.json")
    campos = ("modelo_elegido", "prueba", "n", "fechas", "comparacion_prueba", "roc", "por_tramo_anticipacion",
              "auc_prueba_sin_citas_mismo_dia")
    return {**{k: info.get(k) for k in campos},
            "importancia": [{"variable": NOMBRES_LEGIBLES.get(k, k), "valor": v} for k, v in info["importancia"].items()],
            "segmentacion": (segmentacion or {}).get("resultados"), "pruebas": pruebas}


# ------------------------------------------------------------------ canales
@rutas.get("/canales")
def ver_canales():
    c = nucleo.canales()

    def calcular():
        d = almacen.listar_destinatarios()
        if d.empty:
            return {"destinatarios": [], "con_telegram": []}
        con_tg = d[(d["canal"] == "telegram") & (d["activo"] == 1)]["id_paciente"].tolist()
        d["destino"] = d["destino"].map(lambda t: t[:3] + "•" * max(len(t) - 5, 0) + t[-2:])
        return {"destinatarios": nucleo.registros(d.head(300)), "con_telegram": con_tg}
    return {"telegram": bool(c["telegram"]), "twilio": bool(c["twilio"]),
            **nucleo.cache.obtener("canales", calcular, ttl=10)}


@rutas.post("/canales/verificar")
def verificar_telegram():
    tg = nucleo.canales()["telegram"]
    if not tg:
        raise HTTPException(409, "Telegram no está configurado.")
    return {"usuario": tg.info()["username"]}


class Prueba(BaseModel):
    id_paciente: str = Field(max_length=40)


@rutas.post("/canales/prueba")
def mensaje_de_prueba(p: Prueba):
    tg = nucleo.canales()["telegram"]
    chat = almacen.destinatarios_activos().get((p.id_paciente, "telegram"))
    if not tg or not chat:
        raise HTTPException(409, "El paciente no tiene un Telegram verificado.")
    tg.enviar(chat, "Mensaje de prueba del sistema de gestión de inasistencias.")
    return {"enviado": True}


# ------------------------------------------------------------------ configuración
@rutas.get("/configuracion")
def configuracion():
    s, cfg = nucleo.sistema(), parametros.cfg_activa()
    elegido = s.info["modelo_elegido"]
    return {"vigente": parametros.vigente(), "establecimiento": parametros.establecimiento(), "cortes": s.cortes,
            "horas": cfg.get("reasignacion", {}).get("horas_limite_confirmacion", 24), "efecto": cfg["efecto_canal"],
            "modelo": {"algoritmo": elegido, "datos": s.info["datos"], "auc": s.info["prueba"][elegido]["auc"],
                       "variables": [NOMBRES_LEGIBLES.get(v, v) for v in s.variables]}}


class Parametros(BaseModel):
    capacidad: float = Field(ge=0.05, le=0.5)
    sms: float = Field(ge=0, le=10)
    whatsapp: float = Field(ge=0, le=10)
    llamada: float = Field(gt=0, le=100)
    visita: float = Field(ge=0, le=500)
    consulta: float = Field(ge=0, le=1000)
    establecimiento: str = Field(max_length=80)


@rutas.put("/configuracion")
def guardar_configuracion(p: Parametros):
    valores = p.model_dump()
    nombre = valores.pop("establecimiento")
    parametros.guardar(valores)
    parametros.guardar_establecimiento(nombre)
    return {"guardado": True}


@rutas.delete("/configuracion")
def restablecer_configuracion():
    parametros.restablecer()
    return {"restablecido": True}


# ------------------------------------------------------------------ incorporar un establecimiento
PLANTILLAS = {"datos": ("datos/plantilla_citas.csv", "plantilla_citas.csv", "text/csv"),
              "configuracion": ("config/plantilla_otro_lugar.yaml", "plantilla_otro_lugar.yaml", "application/yaml")}


@rutas.get("/plantillas/{nombre}")
def plantilla(nombre: str):
    if nombre not in PLANTILLAS:
        raise HTTPException(404, "Plantilla no encontrada.")
    ruta, archivo, tipo = PLANTILLAS[nombre]
    return FileResponse(RAIZ / ruta, media_type=tipo, filename=archivo)


def _historial_local(contenido):
    cfg = cargar_config(nucleo.CFG_ESTANDAR)
    try:
        df = pd.read_csv(io.BytesIO(contenido))
        problemas = verificar_columnas(df, cfg, con_objetivo=True)
        if problemas:
            raise HTTPException(422, " ".join(problemas))
        return (*estandarizar(df, cfg), cfg)
    except (ValueError, pd.errors.ParserError, UnicodeDecodeError) as e:
        raise HTTPException(422, f"No se pudo leer el archivo: {e}") from None


def _suficiente(df):
    return len(df) >= 200 and df["falto"].nunique() == 2


@rutas.post("/recalibrar/verificar")
async def verificar_historial(request: Request):
    df, limpieza, _ = await run_in_threadpool(_historial_local, await leer_csv(request))
    return {**limpieza, "suficiente": bool(_suficiente(df))}


@rutas.post("/recalibrar")
async def recalibrar_modelo(request: Request):
    contenido = await leer_csv(request)

    def trabajar():
        df, _, cfg = _historial_local(contenido)
        if not _suficiente(df):
            raise HTTPException(422, "Se necesitan al menos 200 citas con asistencias e inasistencias.")
        nuevo = recalibrar(copy.deepcopy(nucleo.sistema()), df, cfg)      # copia: el modelo en uso no cambia
        buf = io.BytesIO()
        joblib.dump(nuevo, buf)
        return {"detalle": nuevo.info["recalibrado_con"], "modelo": base64.b64encode(buf.getvalue()).decode()}
    return await run_in_threadpool(trabajar)
