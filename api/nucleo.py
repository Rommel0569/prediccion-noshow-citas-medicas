"""Recursos compartidos por la API: modelo, caché de resultados, agenda evaluada y servicios en segundo plano."""
import functools
import json
import logging
import os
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
from noshow.variables import agregar_historial

log = logging.getLogger("noshow")
MODELO = RAIZ / "modelos" / "sistema.joblib"
VIGENTES = ("agendada", "confirmada", "reprogramacion_solicitada")


# ------------------------------------------------------------------ caché
class Cache:
    """Guarda resultados mientras no cambien los datos. `ttl` cubre escrituras hechas por otro proceso."""

    def __init__(self, maximo=32):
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
def explicador():
    """Explica cada predicción comparándola con citas típicas (las de la muestra de entrenamiento)."""
    historial = pd.read_csv(MODELO.with_name(MODELO.stem + "_historial.csv.gz"), parse_dates=["fecha_cita"])
    historial["id_paciente"] = historial["id_paciente"].astype(str).str.replace(r"\.0$", "", regex=True)
    fondo = pd.read_csv(RAIZ / "datos" / "agenda_demo.csv")
    fondo, _ = estandarizar(fondo, cargar_config(agenda_db.CFG_ESTANDAR), con_objetivo=False)
    return Explicador(sistema(), agregar_historial(fondo, historial))


# ------------------------------------------------------------------ agenda evaluada
def agenda():
    """(citas futuras registradas, ya evaluadas por el modelo y con su acción recomendada, configuración)."""
    cfg = parametros.cfg_activa()
    huella = json.dumps(cfg, sort_keys=True, default=str)
    hoy = pd.Timestamp.today().normalize()
    ag = cache.obtener(("agenda", huella, str(hoy.date())),
                       lambda: agenda_db.construir(sistema(), cfg, hoy, estados=VIGENTES))
    return ag, cfg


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
    for paso in (sistema, agenda, explicador):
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
