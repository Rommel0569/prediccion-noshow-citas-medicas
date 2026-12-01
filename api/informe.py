"""Rutas de la pantalla "El modelo": resultados en datos de prueba, seguimiento en el establecimiento y exportación."""
import functools
import json

import pandas as pd
from fastapi import APIRouter, Response
from sklearn.metrics import roc_auc_score

from noshow.config import RAIZ
from noshow.contacto import agenda_db, almacen

from . import nucleo

rutas = APIRouter()
NIVELES = ("alto", "medio", "bajo")
MINIMO_AUC = 30             # con menos citas cerradas el AUC no dice nada
COLUMNAS_CSV = ["id_paciente", "id_cita", "fecha_registro", "fecha_cita", "edad", "zona", "subsidio", "hipertension",
                "diabetes", "recordatorio", "canal_disponible", "servicio", "turno", "falto"]


@functools.lru_cache(maxsize=1)
def _resultados():
    """Calculados por herramientas.resultados_ml sobre el 20 % de prueba; el tamaño del piloto, por herramientas.evaluar."""
    leer = lambda f: json.loads((RAIZ / "modelos" / f).read_text(encoding="utf-8"))
    return {**leer("resultados_ml.json"), "piloto": leer("evaluacion.json")["piloto"]}


@rutas.get("/modelo")
def modelo():
    return _resultados()


@rutas.get("/modelo/seguimiento")
def seguimiento():
    """Lo que el modelo estimó para las citas de este establecimiento frente a lo que realmente ocurrió."""
    def calcular():
        df = almacen.predicciones_y_resultado()
        historial = almacen.historial_de_asistencia()
        salida = {"predicciones": len(df), "pendientes": 0, "cerradas": 0, "inasistencias": 0, "observada": None,
                  "estimada": None, "auc": None, "minimo_auc": MINIMO_AUC, "por_nivel": [], "historial": len(historial)}
        if df.empty:
            return salida
        cerradas = df[df["estado"].isin(["atendida", "no_asistio"])].copy()
        salida["pendientes"] = int(df["estado"].isin(nucleo.VIGENTES).sum())
        salida["cerradas"] = len(cerradas)
        if cerradas.empty:
            return salida
        cerradas["falto"] = (cerradas["estado"] == "no_asistio").astype(int)
        salida.update(inasistencias=int(cerradas["falto"].sum()), observada=float(cerradas["falto"].mean()),
                      estimada=float(cerradas["probabilidad"].mean()))
        if len(cerradas) >= MINIMO_AUC and cerradas["falto"].nunique() == 2:
            salida["auc"] = float(roc_auc_score(cerradas["falto"], cerradas["probabilidad"]))
        for nivel in NIVELES:
            g = cerradas[cerradas["nivel"] == nivel]
            salida["por_nivel"].append({
                "nivel": nivel, "citas": len(g), "inasistencias": int(g["falto"].sum()),
                "observada": float(g["falto"].mean()) if len(g) else None,
                "estimada": float(g["probabilidad"].mean()) if len(g) else None})
        return salida
    return nucleo.cache.obtener("seguimiento", calcular, ttl=10)


@rutas.get("/modelo/historial.csv")
def historial_csv():
    """Historial en el formato estándar: es la entrada de herramientas.recalibrar y herramientas.entrenar."""
    df = almacen.historial_de_asistencia()
    if df.empty:
        df = pd.DataFrame(columns=COLUMNAS_CSV)
    else:
        dest = almacen.destinatarios_activos()
        df["canal_disponible"] = [agenda_db.canal_disponible(i, dest) for i in df["id_paciente"]]
        df["falto"] = (df["estado"] == "no_asistio").astype(int)
        df["zona"] = df["zona"].fillna("").str.upper().replace("", "SIN ZONA")
        df["fecha_registro"] = df["fecha_registro"].fillna(df["fecha_cita"])
        df = df[COLUMNAS_CSV].copy()
        for col in ("id_paciente", "zona", "servicio", "turno"):     # evita fórmulas al abrir en una hoja de cálculo
            df[col] = df[col].map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" else v)
    return Response(df.to_csv(index=False).encode("utf-8"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="historial_citas.csv"'})
