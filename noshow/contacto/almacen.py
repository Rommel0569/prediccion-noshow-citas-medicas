"""Registro persistente de destinatarios, pacientes, citas, contactos, lista de espera y reasignaciones.

Dos modos, según el entorno (en Render, `base_temporal: true` en config/establecimiento.yaml usa SQLite aunque exista
DATABASE_URL, para demostraciones sin base externa: los datos se borran al reiniciar el servidor):
  - Local: SQLite en datos/operacion.db (o la ruta de NOSHOW_DB). Es el modo por defecto.
  - Nube: Postgres, si existe la variable DATABASE_URL (por ejemplo la cadena de conexión de Supabase). Así la web y el servicio
    del bot, que corren por separado, comparten los datos aunque el servidor se reinicie o se duerma.
Solo guarda identificadores anonimizados y el dato de contacto autorizado por el paciente; nunca nombres.
"""
import functools
import os
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from ..config import RAIZ

ESQUEMA = """
CREATE TABLE IF NOT EXISTS destinatarios(
  id_paciente TEXT NOT NULL, canal TEXT NOT NULL, destino TEXT NOT NULL, alta TEXT NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1, verificado INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(id_paciente, canal));
CREATE TABLE IF NOT EXISTS pacientes(
  id_paciente TEXT PRIMARY KEY, edad INTEGER, zona TEXT, subsidio INTEGER DEFAULT 0, hipertension INTEGER DEFAULT 0,
  diabetes INTEGER DEFAULT 0, telefono TEXT, consentimiento INTEGER DEFAULT 0, creado TEXT);
CREATE TABLE IF NOT EXISTS citas(
  id_cita TEXT PRIMARY KEY, id_paciente TEXT NOT NULL, fecha_registro TEXT, fecha_cita TEXT NOT NULL, servicio TEXT,
  turno TEXT, estado TEXT NOT NULL DEFAULT 'agendada', creado TEXT, hora TEXT);
CREATE TABLE IF NOT EXISTS conversaciones(
  id_paciente TEXT PRIMARY KEY, estado TEXT, datos TEXT, actualizado TEXT);
CREATE TABLE IF NOT EXISTS vinculos(
  codigo TEXT PRIMARY KEY, id_paciente TEXT NOT NULL, creado TEXT NOT NULL, vence TEXT NOT NULL, usado INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS contactos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, id_cita TEXT, id_paciente TEXT, canal TEXT, tipo TEXT, fecha_cita TEXT,
  creado TEXT, enviado_en TEXT, estado TEXT, respuesta TEXT, respondido_en TEXT, referencia TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS lista_espera(
  id_espera TEXT PRIMARY KEY, id_paciente TEXT NOT NULL, servicio TEXT, ingreso TEXT, estado TEXT DEFAULT 'esperando');
CREATE TABLE IF NOT EXISTS reasignaciones(
  id INTEGER PRIMARY KEY AUTOINCREMENT, id_cita TEXT, fecha_cita TEXT, servicio TEXT, motivo TEXT, id_espera TEXT,
  creado TEXT, estado TEXT);
CREATE TABLE IF NOT EXISTS sistema(clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS predicciones(
  id_cita TEXT PRIMARY KEY, probabilidad REAL NOT NULL, nivel TEXT NOT NULL, modelo TEXT, creado TEXT);
CREATE INDEX IF NOT EXISTS idx_contactos_cita ON contactos(id_cita);
CREATE INDEX IF NOT EXISTS idx_citas_paciente ON citas(id_paciente);
"""

# clave primaria de las tablas donde se usa "insertar o reemplazar" (en Postgres: INSERT ... ON CONFLICT DO UPDATE)
CLAVES = {"destinatarios": ("id_paciente", "canal"), "pacientes": ("id_paciente",), "conversaciones": ("id_paciente",),
          "sistema": ("clave",)}
CON_ID_AUTOMATICO = ("contactos", "reasignaciones")
_ESQUEMA_LISTO = set()
_LIBRES = []                    # conexiones Postgres inactivas, compartidas entre hilos
_CANDADO = threading.Lock()
MAX_LIBRES = 4
_CUPO = threading.BoundedSemaphore(8)      # conexiones simultáneas: los planes gratuitos admiten pocas
LATIDO_BOT = "bot_latido"       # se escribe cada pocos segundos: no cuenta como cambio de datos
_VERSION = 0


def version():
    """Aumenta con cada escritura: permite a la web reutilizar resultados mientras los datos no cambien."""
    return _VERSION


@functools.lru_cache(maxsize=1)
def _temporal_en_archivo():
    try:
        cfg = yaml.safe_load((RAIZ / "config" / "establecimiento.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return False
    return cfg.get("base_temporal") is True


def base_temporal():
    """En el despliegue (Render define RENDER): usar la base propia del servidor. BASE_TEMPORAL=1/0 manda sobre el archivo."""
    valor = os.getenv("BASE_TEMPORAL")
    if valor:
        return valor == "1"
    return bool(os.getenv("RENDER")) and _temporal_en_archivo()


def usa_postgres():
    return bool(os.getenv("DATABASE_URL")) and not base_temporal()


def ruta_db():
    return Path(os.getenv("NOSHOW_DB") or RAIZ / "datos" / "operacion.db")


def ahora():
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ acceso a datos
def _sqlite():
    ruta = ruta_db()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nueva = str(ruta) not in _ESQUEMA_LISTO or not ruta.exists()
    con = sqlite3.connect(ruta, timeout=15)
    con.row_factory = sqlite3.Row
    if nueva:                               # el esquema se revisa una vez por proceso, no en cada consulta
        con.execute("PRAGMA journal_mode=WAL")     # la web, el bot y el planificador leen mientras otro escribe
        con.executescript(ESQUEMA)
        columnas = {f["name"] for f in con.execute("PRAGMA table_info(destinatarios)").fetchall()}
        if "verificado" not in columnas:    # migración de bases creadas antes de la verificación de teléfono
            con.execute("ALTER TABLE destinatarios ADD COLUMN verificado INTEGER NOT NULL DEFAULT 1")
            con.commit()
        if "hora" not in {f["name"] for f in con.execute("PRAGMA table_info(citas)").fetchall()}:
            con.execute("ALTER TABLE citas ADD COLUMN hora TEXT")
            con.commit()
        _ESQUEMA_LISTO.add(str(ruta))
    return con


def _conectar_postgres():
    import psycopg
    from psycopg.rows import dict_row
    url = os.environ["DATABASE_URL"]
    con = psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=15,
                          prepare_threshold=None)     # compatible con el pooler de Neon (pgbouncer)
    if url not in _ESQUEMA_LISTO:
        for sentencia in ESQUEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY").split(";"):
            if sentencia.strip():
                con.execute(sentencia)
        con.execute("ALTER TABLE citas ADD COLUMN IF NOT EXISTS hora TEXT")      # bases creadas antes de la hora
        # Algunos servicios (p. ej. Supabase) publican las tablas en una API propia: con seguridad por fila y sin
        # políticas nadie las lee por ahí; la aplicación, dueña de las tablas, no se ve afectada
        for tabla in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", ESQUEMA):
            con.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        _ESQUEMA_LISTO.add(url)
    return con


@contextmanager
def _postgres():
    """Presta una conexión ya abierta (abrir una por consulta o por hilo es lento en la nube)."""
    with _CUPO, _prestada() as con:
        yield con


@contextmanager
def _prestada():
    with _CANDADO:
        con = _LIBRES.pop() if _LIBRES else None
    if con is None or con.closed:
        con = _conectar_postgres()
    sana = False
    try:
        yield con
        sana = True
    finally:
        with _CANDADO:
            if sana and not con.closed and len(_LIBRES) < MAX_LIBRES:
                _LIBRES.append(con)
                con = None
        if con is not None:
            con.close()


def _descartar_conexiones():
    with _CANDADO:
        viejas, _LIBRES[:] = list(_LIBRES), []
    for con in viejas:
        con.close()


def _a_postgres(sql):
    """Traduce el SQL (estilo SQLite) a Postgres: marcadores, 'insertar o reemplazar' e id automático."""
    m = re.match(r"\s*INSERT OR REPLACE INTO (\w+)\(([^)]*)\)\s*VALUES(.*)", sql, re.S)
    if m:
        tabla, cols = m.group(1), [c.strip() for c in m.group(2).split(",")]
        claves = CLAVES[tabla]
        sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in claves)
        sql = (f"INSERT INTO {tabla}({', '.join(cols)}) VALUES{m.group(3)} "
               f"ON CONFLICT ({', '.join(claves)}) DO UPDATE SET {sets}")
    elif re.match(r"\s*INSERT INTO (%s)\b" % "|".join(CON_ID_AUTOMATICO), sql):
        sql += " RETURNING id"
    return sql.replace("?", "%s")


def _en_postgres(operacion):
    import psycopg
    for intento in (1, 2):              # una conexión inactiva puede haberse cerrado: se reabre y se reintenta
        try:
            with _postgres() as con:
                return operacion(con)
        except (psycopg.OperationalError, psycopg.InterfaceError):
            _descartar_conexiones()
            if intento == 2:
                raise


def _ejecutar(sql, args=()):
    global _VERSION
    if usa_postgres():
        def operacion(con):
            cur = con.execute(_a_postgres(sql), args)
            fila = cur.fetchone() if cur.description else None
            return fila["id"] if fila else None
        resultado = _en_postgres(operacion)
    else:
        con = _sqlite()
        try:
            with con:
                resultado = con.execute(sql, args).lastrowid
        finally:
            con.close()
    if not (args and args[0] == LATIDO_BOT):
        _VERSION += 1
    return resultado


def _consultar(sql, args=()):
    if usa_postgres():
        return _en_postgres(lambda con: list(con.execute(_a_postgres(sql), args).fetchall()))
    con = _sqlite()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def _df(sql, args=()):
    return pd.DataFrame(_consultar(sql, args))


# ------------------------------------------------------------------ destinatarios y vínculos
def registrar_destinatario(id_paciente, canal, destino, verificado=1):
    _ejecutar("INSERT OR REPLACE INTO destinatarios(id_paciente,canal,destino,alta,activo,verificado) VALUES(?,?,?,?,1,?)",
              (str(id_paciente), canal, str(destino), ahora(), int(verificado)))


def verificar_destinatario(id_paciente, canal):
    _ejecutar("UPDATE destinatarios SET verificado=1 WHERE id_paciente=? AND canal=?", (str(id_paciente), canal))


def desactivar_destinatario(id_paciente=None, canal=None, destino=None):
    cond, args = [], []
    for col, v in (("id_paciente", id_paciente), ("canal", canal), ("destino", destino)):
        if v is not None:
            cond.append(f"{col}=?"); args.append(str(v))
    if cond:
        _ejecutar("UPDATE destinatarios SET activo=0 WHERE " + " AND ".join(cond), tuple(args))


def destinatarios_activos():
    """{(id_paciente, canal): destino} de quienes autorizaron el contacto y tienen el canal verificado."""
    return {(r["id_paciente"], r["canal"]): r["destino"]
            for r in _consultar("SELECT * FROM destinatarios WHERE activo=1 AND verificado=1")}


def listar_destinatarios():
    return _df("SELECT id_paciente, canal, destino, alta, activo, verificado FROM destinatarios ORDER BY alta DESC")


def id_por_destino(canal, destino, solo_verificados=True):
    sql = "SELECT id_paciente FROM destinatarios WHERE canal=? AND destino=? AND activo=1"
    r = _consultar(sql + (" AND verificado=1" if solo_verificados else "") + " ORDER BY alta DESC", (canal, str(destino)))
    return r[0]["id_paciente"] if r else None


# ------------------------------------------------------------------ pacientes (admisión)
def registrar_paciente(id_paciente, edad, zona, subsidio, hipertension, diabetes, telefono, consentimiento):
    _ejecutar("INSERT OR REPLACE INTO pacientes(id_paciente,edad,zona,subsidio,hipertension,diabetes,telefono,consentimiento,creado) "
              "VALUES(?,?,?,?,?,?,?,?,?)", (str(id_paciente), int(edad), zona or "", int(subsidio), int(hipertension),
                                            int(diabetes), telefono or "", int(consentimiento), ahora()))


def obtener_paciente(id_paciente):
    r = _consultar("SELECT * FROM pacientes WHERE id_paciente=?", (str(id_paciente),))
    return r[0] if r else None


def telefono_de_paciente(id_paciente):
    """Teléfono registrado en admisión, o el cargado como destinatario de pruebas."""
    p = obtener_paciente(id_paciente)
    if p and p["telefono"]:
        return p["telefono"]
    r = _consultar("SELECT destino FROM destinatarios WHERE id_paciente=? AND canal='telefono' AND activo=1", (str(id_paciente),))
    return r[0]["destino"] if r else None


def datos_pacientes():
    return _df("SELECT * FROM pacientes")


def listar_pacientes():
    """Pacientes registrados con el estado de su vinculación a Telegram."""
    return _df("""SELECT p.id_paciente, p.edad, p.zona, p.telefono, p.consentimiento, p.creado,
                  CASE WHEN d.id_paciente IS NULL THEN 'Sin vincular'
                       WHEN d.verificado=1 THEN 'Verificado' ELSE 'Pendiente de verificación' END AS vinculacion
                  FROM pacientes p LEFT JOIN destinatarios d
                    ON d.id_paciente=p.id_paciente AND d.canal='telegram' AND d.activo=1
                  ORDER BY p.creado DESC""")


def crear_vinculo(id_paciente, dias=7):
    """Código de un solo uso que el establecimiento entrega al paciente para vincular su Telegram."""
    codigo = secrets.token_urlsafe(6)
    _ejecutar("INSERT INTO vinculos(codigo,id_paciente,creado,vence) VALUES(?,?,?,?)",
              (codigo, str(id_paciente), ahora(), (datetime.now() + timedelta(days=dias)).isoformat(timespec="seconds")))
    return codigo


def consumir_vinculo(codigo):
    r = _consultar("SELECT * FROM vinculos WHERE codigo=? AND usado=0", (codigo,))
    if not r or r[0]["vence"] < ahora():
        return None
    _ejecutar("UPDATE vinculos SET usado=1 WHERE codigo=?", (codigo,))
    return r[0]["id_paciente"]


# ------------------------------------------------------------------ contactos
def registrar_contacto(id_cita, id_paciente, canal, tipo, fecha_cita, estado, referencia=None, error=None):
    enviado = ahora() if estado == "enviado" else None
    return _ejecutar(
        "INSERT INTO contactos(id_cita,id_paciente,canal,tipo,fecha_cita,creado,enviado_en,estado,referencia,error) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (str(id_cita), str(id_paciente), canal, tipo, str(fecha_cita)[:10], ahora(), enviado, estado, referencia, error))


def contactos_existentes():
    """Conjunto {(id_cita, tipo)} ya gestionado. Un envío con error se reintenta, hasta 3 veces."""
    hechos = {(r["id_cita"], r["tipo"]) for r in _consultar("SELECT id_cita,tipo FROM contactos WHERE estado!='error'")}
    agotados = _consultar("SELECT id_cita,tipo FROM contactos WHERE estado='error' GROUP BY id_cita,tipo HAVING COUNT(*)>=3")
    return hechos | {(r["id_cita"], r["tipo"]) for r in agotados}


def contar_errores(id_cita, tipo):
    r = _consultar("SELECT COUNT(*) AS n FROM contactos WHERE id_cita=? AND tipo=? AND estado='error'", (str(id_cita), tipo))
    return int(r[0]["n"])


def listar_contactos():
    return _df("SELECT * FROM contactos ORDER BY id DESC")


def pendientes_manuales():
    return _df("SELECT id,id_cita,id_paciente,canal,tipo,fecha_cita,creado,referencia FROM contactos "
               "WHERE estado='pendiente_manual' ORDER BY fecha_cita, id")


def registrar_respuesta(id_cita, respuesta):
    """Respuesta del paciente a su último contacto de la cita (confirmo, cancelo, reprogramo)."""
    _ejecutar("UPDATE contactos SET respuesta=?, respondido_en=? WHERE id=("
              "SELECT MAX(id) FROM contactos WHERE id_cita=? AND estado IN ('enviado','pendiente_manual','realizado'))",
              (respuesta, ahora(), str(id_cita)))
    _aplicar_a_cita(id_cita, respuesta)


def _aplicar_a_cita(id_cita, respuesta):
    nuevo = {"confirmo": "confirmada", "cancelo": "cancelada", "reprogramo": "reprogramacion_solicitada"}.get(respuesta)
    if nuevo:
        _ejecutar("UPDATE citas SET estado=? WHERE id_cita=? AND estado IN ('agendada','confirmada','reprogramacion_solicitada')",
                  (nuevo, str(id_cita)))


def registrar_resultado_manual(id_contacto, respuesta):
    """Resultado de una llamada o visita hecha por el personal."""
    _ejecutar("UPDATE contactos SET estado='realizado', enviado_en=COALESCE(enviado_en,?), respuesta=?, respondido_en=? WHERE id=?",
              (ahora(), respuesta, ahora(), int(id_contacto)))
    r = obtener_contacto(id_contacto)
    if r and r["id_cita"]:
        _aplicar_a_cita(r["id_cita"], respuesta)


def obtener_contacto(id_contacto):
    r = _consultar("SELECT * FROM contactos WHERE id=?", (int(id_contacto),))
    return r[0] if r else None


def segundos_desde_ultima_llamada(id_paciente):
    r = _consultar("SELECT MAX(enviado_en) AS ultimo FROM contactos WHERE id_paciente=? AND canal='llamada' AND referencia IS NOT NULL",
                   (str(id_paciente),))
    if not r or not r[0]["ultimo"]:
        return None
    return (datetime.now() - datetime.fromisoformat(r[0]["ultimo"])).total_seconds()


def id_paciente_de_cita(id_cita):
    r = _consultar("SELECT id_paciente FROM contactos WHERE id_cita=? ORDER BY id DESC LIMIT 1", (str(id_cita),))
    return r[0]["id_paciente"] if r else None


# ------------------------------------------------------------------ lista de espera y reasignaciones
def agregar_espera(id_paciente, servicio=""):
    n = _consultar("SELECT COUNT(*) AS n FROM lista_espera")[0]["n"] + 1
    id_espera = f"E{n:04d}"
    _ejecutar("INSERT INTO lista_espera(id_espera,id_paciente,servicio,ingreso,estado) VALUES(?,?,?,?, 'esperando')",
              (id_espera, str(id_paciente), servicio or "", ahora()))
    return id_espera


def listar_espera():
    return _df("SELECT id_espera,id_paciente,servicio,ingreso,estado FROM lista_espera ORDER BY ingreso")


def actualizar_espera(id_espera, estado):
    _ejecutar("UPDATE lista_espera SET estado=? WHERE id_espera=?", (estado, id_espera))


def crear_reasignacion(id_cita, fecha_cita, servicio, motivo, id_espera, estado):
    return _ejecutar("INSERT INTO reasignaciones(id_cita,fecha_cita,servicio,motivo,id_espera,creado,estado) VALUES(?,?,?,?,?,?,?)",
                     (str(id_cita), str(fecha_cita)[:10], servicio or "", motivo, id_espera, ahora(), estado))


def reasignaciones_vigentes():
    """Cupos que ya tienen una oferta vigente o aceptada (no se vuelven a ofrecer)."""
    return {r["id_cita"] for r in _consultar("SELECT id_cita FROM reasignaciones WHERE estado IN ('ofrecida','aceptada','asignada_manual')")}


def listar_reasignaciones():
    return _df("SELECT id,id_cita,fecha_cita,servicio,motivo,id_espera,creado,estado FROM reasignaciones ORDER BY id DESC")


def obtener_reasignacion(id_reasignacion):
    r = _consultar("SELECT * FROM reasignaciones WHERE id=?", (int(id_reasignacion),))
    return r[0] if r else None


def actualizar_reasignacion(id_reasignacion, estado):
    _ejecutar("UPDATE reasignaciones SET estado=? WHERE id=?", (estado, int(id_reasignacion)))


def paciente_de_espera(id_espera):
    r = _consultar("SELECT id_paciente FROM lista_espera WHERE id_espera=?", (id_espera,))
    return r[0]["id_paciente"] if r else None


# ------------------------------------------------------------------ estado del sistema
def leer(clave, defecto=None):
    r = _consultar("SELECT valor FROM sistema WHERE clave=?", (clave,))
    return r[0]["valor"] if r else defecto


def guardar(clave, valor):
    _ejecutar("INSERT OR REPLACE INTO sistema(clave,valor) VALUES(?,?)", (clave, str(valor)))



# ------------------------------------------------------------------ citas
ESTADOS_VIGENTES = ("agendada", "confirmada", "reprogramacion_solicitada")


def agendar_cita(id_paciente, fecha_cita, servicio="", turno="", fecha_registro=None, id_cita=None, hora=""):
    id_cita = id_cita or f"C{datetime.now():%y%m%d%H%M%S}{secrets.token_hex(3).upper()}"
    _ejecutar("INSERT INTO citas(id_cita,id_paciente,fecha_registro,fecha_cita,servicio,turno,estado,creado,hora) "
              "VALUES(?,?,?,?,?,?, 'agendada', ?, ?)",
              (id_cita, str(id_paciente), str(fecha_registro or datetime.now().date()), str(fecha_cita)[:10],
               servicio or "", turno or "", ahora(), hora or ""))
    return id_cita


def obtener_cita(id_cita):
    r = _consultar("SELECT * FROM citas WHERE id_cita=?", (str(id_cita),))
    return r[0] if r else None


def citas_por_id():
    """Todas las citas indexadas por su número (una sola consulta, en lugar de una por cita)."""
    return {r["id_cita"]: r for r in _consultar("SELECT * FROM citas")}


def citas_de_paciente(id_paciente, desde=None, solo_vigentes=True):
    sql, args = "SELECT * FROM citas WHERE id_paciente=?", [str(id_paciente)]
    if desde:
        sql += " AND fecha_cita>=?"; args.append(str(desde)[:10])
    if solo_vigentes:
        sql += " AND estado IN ('agendada','confirmada','reprogramacion_solicitada')"
    return _consultar(sql + " ORDER BY fecha_cita", tuple(args))


def listar_citas():
    return _df("SELECT * FROM citas ORDER BY fecha_cita DESC, creado DESC")


def actualizar_estado_cita(id_cita, estado):
    _ejecutar("UPDATE citas SET estado=? WHERE id_cita=?", (estado, str(id_cita)))


def registrar_asistencia(id_cita, asistio):
    """Resultado real de la cita: alimenta el historial de inasistencias previas del paciente."""
    actualizar_estado_cita(id_cita, "atendida" if asistio else "no_asistio")


# ------------------------------------------------------------------ predicciones y seguimiento del modelo
def guardar_prediccion(id_cita, probabilidad, nivel, modelo):
    """Conserva la primera predicción de cada cita: es la que luego se compara con lo que ocurrió."""
    _ejecutar("INSERT INTO predicciones(id_cita,probabilidad,nivel,modelo,creado) VALUES(?,?,?,?,?) "
              "ON CONFLICT(id_cita) DO NOTHING", (str(id_cita), float(probabilidad), str(nivel), modelo, ahora()))


def citas_con_prediccion():
    return {r["id_cita"] for r in _consultar("SELECT id_cita FROM predicciones")}


def predicciones_y_resultado():
    """Cada predicción guardada junto con el estado actual de su cita."""
    return _df("SELECT p.id_cita, p.probabilidad, p.nivel, p.modelo, c.estado, c.fecha_cita "
               "FROM predicciones p JOIN citas c ON c.id_cita=p.id_cita")


def historial_de_asistencia():
    """Citas con resultado conocido y los datos del paciente: lo que se necesita para recalibrar o reentrenar."""
    return _df("""SELECT c.id_cita, c.id_paciente, c.fecha_registro, c.fecha_cita, p.edad, p.zona, p.subsidio, p.hipertension,
                  p.diabetes, c.servicio, c.turno, c.estado,
                  CASE WHEN EXISTS(SELECT 1 FROM contactos k WHERE k.id_cita=c.id_cita AND k.tipo<>'consulta'
                                   AND k.estado IN ('enviado','realizado')) THEN 1 ELSE 0 END AS recordatorio
                  FROM citas c JOIN pacientes p ON p.id_paciente=c.id_paciente
                  WHERE c.estado IN ('atendida','no_asistio') ORDER BY c.fecha_cita, c.creado""")


# ------------------------------------------------------------------ estado de la conversación
def estado_conversacion(id_paciente):
    r = _consultar("SELECT estado, datos FROM conversaciones WHERE id_paciente=?", (str(id_paciente),))
    return (r[0]["estado"], r[0]["datos"]) if r else (None, None)


def guardar_conversacion(id_paciente, estado, datos=""):
    _ejecutar("INSERT OR REPLACE INTO conversaciones(id_paciente,estado,datos,actualizado) VALUES(?,?,?,?)",
              (str(id_paciente), estado, datos, ahora()))


def limpiar_conversacion(id_paciente):
    _ejecutar("DELETE FROM conversaciones WHERE id_paciente=?", (str(id_paciente),))


def derivar_a_personal(id_paciente, motivo, id_cita=""):
    """El paciente pide hablar con una persona: queda como gestión pendiente del personal."""
    return _ejecutar(
        "INSERT INTO contactos(id_cita,id_paciente,canal,tipo,fecha_cita,creado,estado,referencia) VALUES(?,?,?,?,?,?,?,?)",
        (str(id_cita), str(id_paciente), "personal", "consulta", "", ahora(), "pendiente_manual", motivo[:200]))





