"""Recursos compartidos por la API: modelo, caché de resultados, agenda priorizada y servicios en segundo plano."""
import functools
import io
import json
import logging
import os
import secrets
import threading
import time
from collections import OrderedDict

import pandas as pd

from noshow import parametros
from noshow.config import RAIZ, cargar_config
from noshow.contacto import agenda_db, almacen, servicio, trabajador
from noshow.contacto.canales import cargar_canales
from noshow.datos import estandarizar
from noshow.modelo import Explicador, SistemaRiesgo
from noshow.recomendacion import ordenar_por_prioridad, recomendar, simular_canales
from noshow.variables import agregar_historial

log = logging.getLogger("noshow")
MODELO = RAIZ / "modelos" / "sistema.joblib"
CFG_ESTANDAR = "config/formato_estandar.yaml"
VIGENTES = ("agendada", "confirmada", "reprogramacion_solicitada")


def en_nube():
    """En la nube (Postgres) la agenda sale de las citas registradas; la demostración de 8 895 citas no se carga."""
    return almacen.usa_postgres() or bool(os.getenv("NOSHOW_SIN_DEMO"))


# ------------------------------------------------------------------ caché
class Cache:
    """Guarda resultados mientras no cambien los datos. `ttl` cubre escrituras hechas por otro proceso."""

    def __init__(self, maximo=48):
        self.datos, self.candados, self.maximo = OrderedDict(), {}, maximo
        self.guardia = threading.Lock()

    def obtener(self, clave, calcular, ttl=30, version=None):
        version = almacen.version() if version is None else version
        with self.guardia:
            candado = self.candados.setdefault(clave, threading.Lock())
        with candado:                       # dos peticiones iguales no calculan dos veces
            e = self.datos.get(clave)
            if e and e[0] == version and time.monotonic() - e[1] < ttl:
                return e[2]
            valor = calcular()
            with self.guardia:
                self.datos[clave] = (version, time.monotonic(), valor)
                self.datos.move_to_end(clave)
                while len(self.datos) > self.maximo:
                    vieja, _ = self.datos.popitem(last=False)
                    self.candados.pop(vieja, None)
            return valor


cache = Cache()


def canales():
    return cargar_canales()


def usuario_bot(tg):
    """Nombre del bot (se consulta a Telegram una sola vez)."""
    return cache.obtener(("bot", tg.token, tg.base), lambda: tg.info()["username"], ttl=3600, version=0)


# ------------------------------------------------------------------ modelo
_candado_carga = threading.RLock()


def _una_vez(funcion):
    guardado = functools.lru_cache(maxsize=None)(funcion)

    @functools.wraps(funcion)
    def seguro():
        with _candado_carga:                # la precarga y una petición no cargan lo mismo a la vez
            return guardado()
    return seguro


@_una_vez
def sistema():
    return SistemaRiesgo.cargar(MODELO)


@_una_vez
def historial():
    h = pd.read_csv(MODELO.with_name(MODELO.stem + "_historial.csv.gz"), parse_dates=["fecha_cita"])
    h["id_paciente"] = h["id_paciente"].astype(str).str.replace(r"\.0$", "", regex=True)
    return h


@_una_vez
def explicador():
    fondo = pd.read_csv(RAIZ / "datos" / "agenda_demo.csv")
    fondo, _ = estandarizar(fondo, cargar_config(CFG_ESTANDAR), con_objetivo=False)
    return Explicador(sistema(), agregar_historial(fondo, historial()))


@_una_vez
def ejemplos():
    """Dos pacientes del historial para casos de ejemplo: con inasistencias reiteradas y sin ninguna."""
    g = historial().groupby("id_paciente")["falto"].agg(["size", "sum"])
    return {"alto": str(g.sort_values("sum", ascending=False).index[0]),
            "bajo": str(g[(g["size"] >= 3) & (g["sum"] == 0)].index[0])}


def datos_del_paciente(id_paciente, fecha_cita):
    """Lo que admisión ya guarda del paciente: así no hay que digitarlo al programar la cita."""
    h = historial()
    h = h[h["id_paciente"] == id_paciente]
    if h.empty:
        p = almacen.obtener_paciente(id_paciente)
        if not p:
            return None
        pasadas = [c for c in almacen.citas_de_paciente(id_paciente, solo_vigentes=False)
                   if c["estado"] in ("atendida", "no_asistio") and c["fecha_cita"] < str(fecha_cita)]
        return {"edad": int(p["edad"]), "zona": p["zona"], "subsidio": bool(p["subsidio"]),
                "hipertension": bool(p["hipertension"]), "diabetes": bool(p["diabetes"]),
                "faltas_previas": sum(c["estado"] == "no_asistio" for c in pasadas), "citas_previas": len(pasadas),
                "ultima_cita": max((c["fecha_cita"] for c in pasadas), default=None)}
    antes = h[h["fecha_cita"] < pd.Timestamp(fecha_cita)]
    ult = h.sort_values("fecha_cita").iloc[-1]
    return {
        "edad": int(ult["edad"]), "zona": str(ult.get("zona", "")), "subsidio": bool(ult.get("subsidio", 0)),
        "hipertension": bool(ult.get("hipertension", 0)), "diabetes": bool(ult.get("diabetes", 0)),
        "faltas_previas": int(antes["falto"].sum()), "citas_previas": int(len(antes)),
        "ultima_cita": str(antes["fecha_cita"].max().date()) if len(antes) else None,
    }


# ------------------------------------------------------------------ agenda priorizada
_archivos = OrderedDict()      # agendas cargadas por el usuario: clave -> (nombre, contenido)


def _procesar(contenido, cfg):
    origen = pd.read_csv(io.BytesIO(contenido)) if contenido else pd.read_csv(RAIZ / "datos" / "agenda_demo.csv")
    df, _ = estandarizar(origen, cargar_config(CFG_ESTANDAR), con_objetivo=False)
    df = simular_canales(agregar_historial(df, historial()), cfg)
    s = sistema()
    p = s.probabilidad(df)
    return ordenar_por_prioridad(recomendar(df, p, s.nivel(p), cfg, s.info))


def guardar_archivo(nombre, contenido):
    """Valida y guarda una agenda cargada. Lanza ValueError si no tiene el formato esperado."""
    try:
        ag = _procesar(contenido, parametros.cfg_activa())
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError, KeyError) as e:
        raise ValueError(f"No se pudo leer el archivo: {e}") from None
    clave = secrets.token_hex(6)
    _archivos[clave] = (nombre, contenido)
    while len(_archivos) > 3:               # memoria limitada: se conservan las tres últimas
        _archivos.popitem(last=False)
    return clave, len(ag)


def agenda(fuente=""):
    """(agenda priorizada, configuración, fuente efectiva, nombre de la fuente).

    `fuente`: "registradas", "demo" o "archivo:<clave>". En la nube la demostración no está disponible."""
    cfg = parametros.cfg_activa()
    if fuente.startswith("archivo:") and fuente[8:] not in _archivos:
        fuente = ""
    if not fuente or (fuente == "demo" and en_nube()):
        fuente = "registradas" if en_nube() else "demo"
    huella = json.dumps(cfg, sort_keys=True, default=str)
    if fuente == "registradas":
        def construir():
            ag = agenda_db.construir(sistema(), cfg, pd.Timestamp.today(), estados=VIGENTES)
            if not ag.empty:
                ag["canal_simulado"] = False
            return ag
        ag = cache.obtener(("agenda", fuente, huella, str(pd.Timestamp.today().date())), construir)
        return ag, cfg, fuente, "Citas registradas en el sistema"
    nombre, contenido = _archivos.get(fuente[8:], ("Agenda de demostración", None))
    ag = cache.obtener(("agenda", fuente, huella), lambda: _procesar(contenido, cfg), ttl=86400, version=0)
    return ag, cfg, fuente, nombre


# ------------------------------------------------------------------ servicios en segundo plano
def _vigilar():
    """Mantiene encendidos el bot y el planificador dentro del mismo proceso de la web (menos memoria)."""
    cada = int(os.getenv("CICLO_SEGUNDOS", "300"))
    hilo = None
    while True:
        try:
            c = canales()
            # si otro proceso atiende el bot (p. ej. la instancia anterior durante un despliegue) se espera a que termine
            if c["telegram"] and (hilo is None or not hilo.is_alive()) and not servicio.activo():
                detener = threading.Event()
                hilo = threading.Thread(target=servicio.bucle, args=(c["telegram"], detener), daemon=True, name="bot")
                hilo.start()
                threading.Thread(target=trabajador.bucle, args=(c, sistema(), detener, cada), daemon=True,
                                 name="planificador").start()
                log.info("Bot y planificador iniciados (ciclo de %s s).", cada)
        except Exception as e:                                  # base o red caídas: se reintenta
            log.warning("Servicios: %s", type(e).__name__)
        time.sleep(20)


def _precalentar():
    """Carga el modelo y la agenda antes de que alguien los pida, para que la primera pantalla sea inmediata."""
    for paso in (sistema, historial, ejemplos, lambda: agenda(""), explicador):
        try:
            paso()
        except Exception as e:
            log.warning("Precarga: %s: %s", type(e).__name__, e)


def iniciar_servicios():
    threading.Thread(target=_precalentar, daemon=True, name="precarga").start()
    if os.getenv("NOSHOW_BOT") == "1":      # solo en el despliegue (o si se pide): dos bots a la vez se estorban
        threading.Thread(target=_vigilar, daemon=True, name="vigilante").start()


# ------------------------------------------------------------------ formato de respuesta
def registros(df):
    """DataFrame -> lista de diccionarios apta para JSON (sin NaN ni tipos de numpy; fechas AAAA-MM-DD)."""
    if df is None or len(df) == 0:
        return []
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = df[col].dt.strftime("%Y-%m-%d")
    return json.loads(df.to_json(orient="records", force_ascii=False))
