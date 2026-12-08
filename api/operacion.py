"""Rutas del personal de admisión y citas: pendientes del día, pacientes, citas, llamadas y lista de espera."""
import logging
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from noshow import NOMBRES_LEGIBLES, parametros
from noshow.contacto import agenda_db, almacen, despacho, mensajes, reasignacion, respuestas, servicio, trabajador
from noshow.contacto.canales import ErrorCanal
from noshow.recomendacion import recomendar
from noshow.variables import agregar_historial

from . import nucleo

log = logging.getLogger("noshow")
rutas = APIRouter()
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
DIAS_PROXIMOS = 7
ESPERA_ENTRE_LLAMADAS = 60      # segundos: evita llamar dos veces al mismo paciente por un doble clic


def _id(texto):
    texto = str(texto).strip()
    if not 1 <= len(texto) <= 40:
        raise HTTPException(422, "Ingrese un N.° de historia clínica válido.")
    return texto


def _paciente(id_paciente):
    p = almacen.obtener_paciente(_id(id_paciente))
    if not p:
        raise HTTPException(404, "El paciente no está registrado. Regístrelo en Pacientes.")
    return p


def _cita(id_cita):
    c = almacen.obtener_cita(id_cita)
    if not c:
        raise HTTPException(404, "La cita no existe.")
    return c


# ------------------------------------------------------------------ estado general y envíos
@rutas.get("/estado")
def estado():
    def calcular():
        c = nucleo.canales()
        return {"canales": {"telegram": bool(c["telegram"]), "twilio": bool(c["twilio"])},
                "bot_activo": servicio.activo(), "manual": trabajador.modo_manual(), "base_temporal": almacen.base_temporal(),
                "hora": almacen.ahora(),
                "establecimiento": parametros.establecimiento()}
    return nucleo.cache.obtener("estado", calcular, ttl=10)


@rutas.get("/catalogos")
def catalogos():
    return {"zonas": parametros.distritos(), "servicios": parametros.servicios()}


class Modo(BaseModel):
    manual: bool


@rutas.put("/modo")
def cambiar_modo(m: Modo):
    """Envíos automáticos, o modo manual: el sistema solo prepara las gestiones y el personal llama o escribe."""
    almacen.guardar(trabajador.MODO_MANUAL, "1" if m.manual else "0")
    return {"manual": m.manual}


@rutas.post("/contactar")
def contactar_ahora():
    """Ejecuta ya la revisión que el sistema hace solo cada pocos minutos."""
    return {"resultado": trabajador.ciclo(nucleo.canales(), nucleo.sistema())}


# ------------------------------------------------------------------ pendientes del día
def _citas_evaluadas():
    ag, _ = nucleo.agenda()
    if ag.empty:
        return {}
    v = ag[["id_cita", "probabilidad", "nivel", "accion"]]
    return {r["id_cita"]: r for r in nucleo.registros(v)}


def _liberables():
    ag, cfg = nucleo.agenda()
    lib = reasignacion.cupos_liberables(ag, _horas(cfg), datetime.now())
    if not lib.empty:
        lib = lib[~lib["id_cita"].isin(almacen.reasignaciones_vigentes())].copy()
        lib["fecha_cita"] = lib["fecha_cita"].astype(str)
    return nucleo.registros(lib)


def _horas(cfg):
    return cfg.get("reasignacion", {}).get("horas_limite_confirmacion", 24)


@rutas.get("/hoy")
def hoy():
    def calcular():
        hoy_, limite = str(date.today()), str(date.today() + timedelta(DIAS_PROXIMOS))
        citas, dest = almacen.citas_por_id(), almacen.destinatarios_activos()
        evaluadas, nombre = _citas_evaluadas(), parametros.establecimiento()
        contactos_df = almacen.listar_contactos()
        todos = contactos_df.to_dict("records") if not contactos_df.empty else []
        sin_respuesta = Counter(c["id_cita"] for c in todos if c["respuesta"] == "sin_respuesta" and c["id_cita"])

        pendientes, vistos = [], set()
        for p in reversed(todos):                               # del más antiguo al más reciente
            if p["estado"] != "pendiente_manual":
                continue
            c = citas.get(p["id_cita"])
            if p["tipo"] != "consulta" and c and (c["fecha_cita"] < hoy_ or c["estado"] != "agendada"):
                continue                                        # la cita ya pasó o el paciente ya respondió
            clave = (p["id_paciente"], p["id_cita"], p["tipo"] == "consulta")
            if clave in vistos:
                continue
            vistos.add(clave)
            guion = None if p["tipo"] == "consulta" else despacho.guion(
                p["tipo"], p["fecha_cita"], (c or {}).get("servicio") or "", nombre, (c or {}).get("hora") or "")
            pendientes.append({
                "id": int(p["id"]), "tipo": p["tipo"], "id_paciente": p["id_paciente"], "id_cita": p["id_cita"],
                "fecha_cita": p["fecha_cita"], "motivo": p["referencia"] if isinstance(p["referencia"], str) else "",
                "mensaje": guion, "telefono": dest.get((p["id_paciente"], "telefono"), ""),
                "intentos": sin_respuesta.get(p["id_cita"], 0),
                "nivel": evaluadas.get(p["id_cita"], {}).get("nivel"),
                "probabilidad": evaluadas.get(p["id_cita"], {}).get("probabilidad")})
        pendientes.sort(key=lambda x: (x["fecha_cita"] or "9999", -(x["probabilidad"] or 0)))

        proximas, reprogramar = [], []
        for c in citas.values():
            if c["fecha_cita"] < hoy_ or c["estado"] not in nucleo.VIGENTES:
                continue
            fila = {**{k: c[k] for k in ("id_cita", "id_paciente", "fecha_cita", "servicio", "turno", "estado", "hora")},
                    **{k: evaluadas.get(c["id_cita"], {}).get(k) for k in ("probabilidad", "nivel", "accion")},
                    "con_telefono": (c["id_paciente"], "telefono") in dest}
            if c["estado"] == "reprogramacion_solicitada":
                reprogramar.append(fila)
            elif c["fecha_cita"] <= limite:
                proximas.append(fila)
        orden = {"agendada": 0, "confirmada": 1}
        proximas.sort(key=lambda x: (orden[x["estado"]], x["fecha_cita"], -(x["probabilidad"] or 0)))
        cupos = _liberables()
        return {"pendientes": pendientes, "reprogramar": sorted(reprogramar, key=lambda x: x["fecha_cita"]),
                "proximas": proximas[:200], "dias": DIAS_PROXIMOS, "cupos_libres": len(cupos),
                "sin_confirmar": sum(f["estado"] == "agendada" for f in proximas),
                "confirmadas": sum(f["estado"] == "confirmada" for f in proximas)}
    return nucleo.cache.obtener(("hoy", str(date.today())), calcular, ttl=15)


# ------------------------------------------------------------------ pacientes
class Paciente(BaseModel):
    id_paciente: str = Field(max_length=40)
    edad: int = Field(ge=0, le=110)
    zona: str = Field("", max_length=80)
    telefono: str = Field(max_length=30)
    subsidio: bool = False
    hipertension: bool = False
    diabetes: bool = False
    consentimiento: bool = False
    actualizar: bool = False


def _qr(texto):
    import segno
    return segno.make(texto, error="m").svg_data_uri(scale=6, border=2, dark="#14263B", light="#FFFFFF")


def _enlace(id_paciente, tg):
    enlace = f"https://t.me/{nucleo.usuario_bot(tg)}?start={almacen.crear_vinculo(id_paciente)}"
    return {"id_paciente": id_paciente, "enlace": enlace, "qr": _qr(enlace)}


@rutas.get("/pacientes")
def pacientes():
    def calcular():
        p = almacen.listar_pacientes()
        if p.empty:
            return []
        p = p.drop_duplicates("id_paciente")
        p["telefono"] = p["telefono"].map(lambda t: "•" * max(len(t) - 3, 0) + t[-3:] if t else "")
        hoy_ = str(date.today())
        proximas = {}
        for c in sorted(almacen.citas_por_id().values(), key=lambda c: c["fecha_cita"]):
            if c["fecha_cita"] >= hoy_ and c["estado"] in nucleo.VIGENTES:
                proximas.setdefault(c["id_paciente"], c["fecha_cita"])
        p["proxima_cita"] = p["id_paciente"].map(proximas)
        return nucleo.registros(p)
    return {"pacientes": nucleo.cache.obtener("pacientes", calcular, ttl=4),
            "telegram": bool(nucleo.canales()["telegram"])}


@rutas.get("/pacientes/{id_paciente}")
def ver_paciente(id_paciente: str):
    p, nombre = _paciente(id_paciente), parametros.establecimiento()
    dest = almacen.destinatarios_activos()
    citas = almacen.citas_de_paciente(p["id_paciente"], desde=date.today())
    pasadas = [c for c in almacen.citas_de_paciente(p["id_paciente"], solo_vigentes=False)
               if c["estado"] in ("atendida", "no_asistio")]
    return {"paciente": {k: p[k] for k in ("id_paciente", "edad", "zona", "subsidio", "hipertension", "diabetes", "telefono")},
            "telefono_autorizado": dest.get((p["id_paciente"], "telefono"), ""),
            "telegram_verificado": (p["id_paciente"], "telegram") in dest,
            "citas": [{**{k: c[k] for k in ("id_cita", "fecha_cita", "servicio", "turno", "estado", "hora")},
                       "guion": mensajes.llamada(c["fecha_cita"], c["servicio"], nombre, c["hora"] or ""),
                       "mensaje": mensajes.confirmacion(c["fecha_cita"], c["servicio"], nombre, c["hora"] or "")} for c in citas],
            "guion": mensajes.llamada_general(nombre), "twilio": bool(nucleo.canales()["twilio"]),
            "historial": {"citas": len(pasadas), "inasistencias": sum(c["estado"] == "no_asistio" for c in pasadas)}}


@rutas.post("/pacientes")
def guardar_paciente(p: Paciente):
    id_paciente = _id(p.id_paciente)
    digitos = "".join(ch for ch in p.telefono if ch.isdigit())
    if not 9 <= len(digitos) <= 15:
        raise HTTPException(422, "Ingrese un teléfono válido (9 dígitos o con prefijo de país).")
    if not p.consentimiento:
        raise HTTPException(422, "Se requiere el consentimiento del paciente para continuar.")
    telefono = "+" + digitos if len(digitos) > 9 else "+51" + digitos
    anterior = almacen.obtener_paciente(id_paciente)
    if anterior and not p.actualizar:
        raise HTTPException(409, "Ese N.° de historia ya está registrado. Búsquelo en la lista y use Editar.")
    almacen.registrar_paciente(id_paciente, p.edad, p.zona, p.subsidio, p.hipertension, p.diabetes, telefono, True)
    almacen.registrar_destinatario(id_paciente, "telefono", telefono)     # con su consentimiento pasa a ser canal
    if anterior and anterior["telefono"] != telefono:       # número nuevo: el Telegram debe volver a verificarse
        almacen.desactivar_destinatario(id_paciente, "telegram")
    tg, vinculo, aviso = nucleo.canales()["telegram"], None, None
    if tg and (id_paciente, "telegram") not in almacen.destinatarios_activos():
        try:
            vinculo = _enlace(id_paciente, tg)
        except ErrorCanal as e:
            aviso = str(e)
    return {"id_paciente": id_paciente, "vinculo": vinculo, "aviso": aviso, "actualizado": bool(anterior)}


@rutas.post("/pacientes/{id_paciente}/enlace")
def nuevo_enlace(id_paciente: str):
    p = _paciente(id_paciente)
    tg = nucleo.canales()["telegram"]
    if not tg:
        raise HTTPException(409, "Telegram no está configurado.")
    return _enlace(p["id_paciente"], tg)


# ------------------------------------------------------------------ citas
class Consulta(BaseModel):
    id_paciente: str = Field(max_length=40)
    fecha_cita: date


def _factor(var, aporte, valor):
    if var == "dias_anticipacion":
        v = f"{int(valor)} días"
    elif var in ("tasa_zona", "tasa_servicio"):
        v = f"{valor * 100:.1f} %".replace(".", ",")
    elif var == "dia_semana":
        v = DIAS[int(valor)]
    elif var in ("subsidio", "hipertension", "diabetes", "turno_tarde"):
        v = "sí" if valor >= 0.5 else "no"
    else:
        v = f"{valor:g}"
    return {"etiqueta": NOMBRES_LEGIBLES[var], "valor": v, "aporte": float(aporte)}


def _caso(p, fecha_cita, servicio="", turno=""):
    """La cita que se evalúa, con los datos del paciente y sus inasistencias anteriores."""
    hoy_ = date.today()
    dest = almacen.destinatarios_activos()
    pasadas = [x for x in almacen.citas_de_paciente(p["id_paciente"], solo_vigentes=False)
               if x["estado"] in ("atendida", "no_asistio") and x["fecha_cita"] < str(fecha_cita)]
    caso = pd.DataFrame([{
        "id_cita": "CASO", "id_paciente": p["id_paciente"], "fecha_registro": pd.Timestamp(hoy_),
        "fecha_cita": pd.Timestamp(fecha_cita), "dias_anticipacion": (fecha_cita - hoy_).days,
        "dia_semana": fecha_cita.weekday(), "edad": p["edad"], "zona": (p["zona"] or "SIN ZONA").upper(),
        "subsidio": p["subsidio"], "hipertension": p["hipertension"], "diabetes": p["diabetes"],
        "canal_disponible": agenda_db.canal_disponible(p["id_paciente"], dest), "servicio": servicio.upper(),
        "turno_tarde": int(turno == "Tarde")}])
    historial = pd.DataFrame({"id_paciente": [x["id_paciente"] for x in pasadas],
                              "fecha_cita": pd.to_datetime([x["fecha_cita"] for x in pasadas]),
                              "falto": [int(x["estado"] == "no_asistio") for x in pasadas]})
    return agregar_historial(caso, historial if len(historial) else None), len(pasadas)


@rutas.post("/evaluar")
def evaluar(c: Consulta):
    """Riesgo de una cita que se quiere dar, con los datos que admisión ya tiene del paciente."""
    p = _paciente(c.id_paciente)
    if c.fecha_cita < date.today():
        raise HTTPException(422, "La fecha de la cita no puede ser anterior a hoy.")
    caso, citas_previas = _caso(p, c.fecha_cita)
    s, cfg = nucleo.sistema(), parametros.cfg_activa()
    prob = s.probabilidad(caso)
    r = recomendar(caso, prob, s.nivel(prob), cfg, s.info).iloc[0]
    try:
        factores = [_factor(*f) for f in nucleo.explicador().explicar(caso)[0]]
    except Exception:                       # la explicación no debe impedir usar la predicción
        factores = []
    return {"probabilidad": float(prob[0]), "nivel": str(r["nivel"]), "accion": r["accion"], "momento": r["momento"],
            "faltas_previas": int(caso["faltas_previas"].iloc[0]), "citas_previas": citas_previas, "factores": factores}


class Cita(BaseModel):
    id_paciente: str = Field(max_length=40)
    fecha_cita: date
    servicio: str = Field(min_length=1, max_length=80)
    turno: Literal["Mañana", "Tarde"] = "Mañana"
    hora: str = Field("", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    reemplaza: str = Field("", max_length=40)


@rutas.post("/citas")
def agendar(c: Cita):
    p = _paciente(c.id_paciente)
    if c.fecha_cita < date.today():
        raise HTTPException(422, "La fecha de la cita no puede ser anterior a hoy.")
    anterior = _cita(c.reemplaza) if c.reemplaza else None
    if anterior and anterior["id_paciente"] != p["id_paciente"]:
        raise HTTPException(422, "La cita que se reprograma es de otro paciente.")
    if any(x["fecha_cita"] == str(c.fecha_cita) and x["servicio"] == c.servicio and x["id_cita"] != c.reemplaza
           for x in almacen.citas_de_paciente(p["id_paciente"], desde=c.fecha_cita)):
        raise HTTPException(409, "El paciente ya tiene una cita de esa especialidad ese día.")
    turno = ("Tarde" if c.hora >= "13:00" else "Mañana") if c.hora else c.turno     # con la hora, el turno se deduce
    caso, _ = _caso(p, c.fecha_cita, c.servicio, turno)
    id_cita = almacen.agendar_cita(p["id_paciente"], c.fecha_cita, c.servicio, turno, hora=c.hora)
    try:                        # se guarda lo que el modelo estimó al dar la cita, para compararlo con lo que ocurra
        s = nucleo.sistema()
        prob = s.probabilidad(caso)
        almacen.guardar_prediccion(id_cita, prob[0], s.nivel(prob)[0], s.nombre_modelo)
    except Exception as e:      # la cita ya está registrada: el planificador volverá a intentarlo
        log.warning("Predicción no guardada: %s", type(e).__name__)
    if anterior and anterior["estado"] in nucleo.VIGENTES:      # el cupo anterior queda libre para la lista de espera
        almacen.actualizar_estado_cita(c.reemplaza, "cancelada")
    return {"id_cita": id_cita}


@rutas.get("/citas")
def citas():
    def calcular():
        df = almacen.listar_citas()
        if df.empty:
            return {"total": 0, "citas": []}
        evaluadas, dest = _citas_evaluadas(), almacen.destinatarios_activos()
        hoy_ = str(date.today())
        orden = pd.concat([df[df["fecha_cita"] >= hoy_].sort_values("fecha_cita"), df[df["fecha_cita"] < hoy_]])
        filas = nucleo.registros(orden.head(600)[["id_cita", "id_paciente", "fecha_cita", "servicio", "turno", "estado", "hora"]])
        for f in filas:
            f["nivel"] = evaluadas.get(f["id_cita"], {}).get("nivel")
            f["probabilidad"] = evaluadas.get(f["id_cita"], {}).get("probabilidad")
            f["con_telefono"] = (f["id_paciente"], "telefono") in dest
        return {"total": len(df), "citas": filas}
    return nucleo.cache.obtener(("citas", str(date.today())), calcular, ttl=15)


class Estado(BaseModel):
    estado: Literal["confirmada", "cancelada", "atendida", "no_asistio"]


@rutas.post("/citas/{id_cita}/estado")
def cambiar_estado(id_cita: str, e: Estado):
    c = _cita(id_cita)
    if e.estado in ("confirmada", "cancelada"):
        if c["estado"] not in nucleo.VIGENTES or c["fecha_cita"] < str(date.today()):
            raise HTTPException(409, "Esa cita ya no se puede modificar.")
        respuesta = "confirmo" if e.estado == "confirmada" else "cancelo"
        almacen.registrar_respuesta(id_cita, respuesta)
    else:
        if c["fecha_cita"] > str(date.today()):
            raise HTTPException(409, "La asistencia se registra el día de la cita o después.")
        almacen.registrar_asistencia(id_cita, e.estado == "atendida")
    return {"estado": e.estado}


# ------------------------------------------------------------------ mensaje enviado a pedido del personal
class Mensaje(BaseModel):
    canal: Literal["telegram", "sms"]


@rutas.post("/citas/{id_cita}/mensaje")
def enviar_mensaje(id_cita: str, m: Mensaje):
    """Pide la confirmación de una cita ahora, por Telegram (con botones) o por SMS, y lo deja en el registro."""
    c = _cita(id_cita)
    if c["estado"] not in nucleo.VIGENTES or c["fecha_cita"] < str(date.today()):
        raise HTTPException(409, "Esa cita ya no está vigente.")
    id_paciente = c["id_paciente"]
    canales, dest, nombre = nucleo.canales(), almacen.destinatarios_activos(), parametros.establecimiento()
    canal = canales["telegram" if m.canal == "telegram" else "twilio"]
    destino = dest.get((id_paciente, "telegram" if m.canal == "telegram" else "telefono"))
    if not canal:
        raise HTTPException(409, "Ese medio no está configurado.")
    if not destino:
        raise HTTPException(409, "El paciente aún no vinculó su Telegram." if m.canal == "telegram"
                            else "El paciente no tiene un teléfono autorizado.")
    hora = c["hora"] or ""
    base = (id_cita, id_paciente, m.canal, "confirmacion", c["fecha_cita"])
    with despacho.OPERACION:
        try:
            if m.canal == "telegram":
                referencia = canal.enviar(destino, mensajes.confirmacion(c["fecha_cita"], c["servicio"], nombre, hora),
                                          mensajes.botones_cita(id_cita))
            else:
                referencia = canal.sms(destino, despacho._texto_sms("confirmacion", c["fecha_cita"], c["servicio"], nombre,
                                                                     "", hora))
        except ErrorCanal as e:
            almacen.registrar_contacto(*base, "error", error=str(e))
            raise HTTPException(502, _explicar_fallo(e)) from None
        almacen.registrar_contacto(*base, "enviado", referencia=referencia)
    return {"enviado": True, "plantilla": m.canal == "sms" and bool(getattr(canal, "plantilla_sms", None))}


# ------------------------------------------------------------------ llamadas
ESTADOS_LLAMADA = {"queued": "En cola", "initiated": "Iniciando", "ringing": "Timbrando", "in-progress": "En curso",
                   "completed": "Finalizada", "busy": "Ocupado", "no-answer": "No contestó", "failed": "No se pudo completar",
                   "canceled": "Cancelada"}
FINALES = ("completed", "busy", "no-answer", "failed", "canceled")


def _explicar_fallo(error):
    t = str(error).lower()
    if "expired" in t:
        return "La cuenta de prueba de Twilio venció. Marque desde su teléfono y anote la respuesta."
    if "unverified" in t or "not verified" in t:
        return ("La cuenta de prueba de Twilio solo llama a números verificados. Verifique este número en Twilio o marque "
                "desde su teléfono.")
    if "permission" in t or "not authorized to call" in t:
        return "Twilio no tiene habilitadas las llamadas a ese país. Actívelas en Voice > Geo permissions."
    return str(error)


class Llamada(BaseModel):
    id_paciente: str = Field(max_length=40)
    id_cita: str = Field("", max_length=40)


@rutas.post("/llamadas")
def llamar(p: Llamada):
    """Llama al teléfono autorizado del paciente y deja el intento en el registro."""
    paciente = _paciente(p.id_paciente)
    id_paciente = paciente["id_paciente"]
    tw = nucleo.canales()["twilio"]
    if not tw:
        raise HTTPException(409, "Las llamadas desde la web no están configuradas. Marque desde su teléfono.")
    telefono = almacen.destinatarios_activos().get((id_paciente, "telefono"))
    if not telefono:
        raise HTTPException(409, "El paciente no tiene un teléfono autorizado. Actualice sus datos en Pacientes.")
    with despacho.OPERACION:
        hace = almacen.segundos_desde_ultima_llamada(id_paciente)
        if hace is not None and hace < ESPERA_ENTRE_LLAMADAS:
            raise HTTPException(429, f"Acaba de llamar a este paciente. Espere {int(ESPERA_ENTRE_LLAMADAS - hace) + 1} s.")
        cita = almacen.obtener_cita(p.id_cita) if p.id_cita else next(iter(
            almacen.citas_de_paciente(id_paciente, desde=date.today())), None)
        nombre = parametros.establecimiento()
        fecha = cita["fecha_cita"] if cita else ""
        texto = (mensajes.llamada(fecha, cita["servicio"], nombre, cita["hora"] or "") if cita
                 else mensajes.llamada_general(nombre))
        base = (cita["id_cita"] if cita else "", id_paciente, "llamada", "llamada", fecha)
        try:
            referencia = tw.llamar(telefono, texto)
        except ErrorCanal as e:
            almacen.registrar_contacto(*base, "error", error=str(e))
            raise HTTPException(502, _explicar_fallo(e)) from None
        id_contacto = almacen.registrar_contacto(*base, "enviado", referencia=referencia)
    # con una dirección fija (TwiML Bin o de prueba) el audio no es el texto que prepara el sistema
    return {"id_contacto": id_contacto, "mensaje": texto, "mensaje_propio": bool(tw.url_publica or not tw.url_llamada)}


@rutas.get("/llamadas/{id_contacto}")
def estado_de_llamada(id_contacto: int):
    c = almacen.obtener_contacto(id_contacto)
    tw = nucleo.canales()["twilio"]
    if not c or c["canal"] != "llamada" or not c["referencia"] or not tw:
        raise HTTPException(404, "No hay una llamada del sistema con ese número.")
    estado_, segundos = tw.estado_llamada(c["referencia"])
    return {"estado": estado_, "texto": ESTADOS_LLAMADA.get(estado_, estado_), "segundos": segundos,
            "final": estado_ in FINALES}


class Resultado(BaseModel):
    id_paciente: str = Field(max_length=40)
    respuesta: Literal["confirmo", "cancelo", "reprogramo", "sin_respuesta", "atendido"]
    id_cita: str = Field("", max_length=40)
    id_llamada: int | None = None       # llamada hecha desde la web
    id_pendiente: int | None = None     # gestión pendiente que se está atendiendo


@rutas.post("/llamadas/resultado")
def anotar_resultado(r: Resultado):
    """Lo que respondió el paciente. "No contestó" deja la gestión pendiente para volver a intentarlo."""
    id_paciente = _paciente(r.id_paciente)["id_paciente"]
    propios = []
    for i in (r.id_llamada, r.id_pendiente):
        c = almacen.obtener_contacto(i) if i else None
        if c and c["id_paciente"] != id_paciente:
            raise HTTPException(422, "El contacto es de otro paciente.")
        propios.append(c)
    llamada, pendiente = propios
    cita = almacen.obtener_cita(r.id_cita) if r.id_cita else None
    if r.respuesta in ("confirmo", "cancelo", "reprogramo") and not (cita or (pendiente or llamada or {}).get("id_cita")):
        raise HTTPException(422, "Esa respuesta necesita una cita.")
    id_cita = cita["id_cita"] if cita and cita["id_paciente"] == id_paciente else (pendiente or llamada or {}).get("id_cita", "")
    if not llamada:         # marcada desde el teléfono del personal: se registra para que figure en el historial
        fecha = cita["fecha_cita"] if cita else ""
        llamada = {"id": almacen.registrar_contacto(id_cita, id_paciente, "llamada", "llamada", fecha, "enviado")}
    cerrar = [llamada["id"]]
    if r.respuesta != "sin_respuesta":
        if pendiente:
            cerrar.append(pendiente["id"])
        otros = almacen.pendientes_manuales()
        if id_cita and not otros.empty:
            cerrar += otros[(otros["id_cita"] == id_cita) & (otros["tipo"] != "consulta")]["id"].tolist()
    for i in dict.fromkeys(int(x) for x in cerrar):
        almacen.registrar_resultado_manual(i, r.respuesta)
    return {"guardado": True}


# ------------------------------------------------------------------ historial de contactos
@rutas.get("/contactos")
def contactos():
    def calcular():
        df = almacen.listar_contactos()
        env = df[df["estado"].isin(["enviado", "realizado"])] if not df.empty else df
        resp = env["respuesta"].fillna("") if not env.empty else pd.Series(dtype=str)
        columnas = ["id", "id_cita", "id_paciente", "canal", "tipo", "fecha_cita", "creado", "enviado_en", "estado",
                    "respuesta", "error"]
        return {"kpis": {"realizados": len(env), "confirmaron": int((resp == "confirmo").sum()),
                         "cancelaron": int((resp == "cancelo").sum()), "reprogramaron": int((resp == "reprogramo").sum())},
                "total": len(df), "historial": nucleo.registros(df.head(300)[columnas]) if not df.empty else []}
    datos = nucleo.cache.obtener("contactos", calcular, ttl=8)
    return {**datos, "bot_activo": servicio.activo(), "telegram": bool(nucleo.canales()["telegram"])}


@rutas.get("/contactos/csv")
def exportar_contactos():
    df = almacen.listar_contactos()
    for col in df.select_dtypes(include=["object", "string"]):     # evita fórmulas al abrir en una hoja de cálculo
        df[col] = df[col].map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" else v)
    return Response(df.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="registro_contactos.csv"'})


@rutas.post("/contactos/consultar")
def consultar_respuestas():
    """Para cuando el bot no está encendido: lee una vez las respuestas pendientes de Telegram."""
    tg = nucleo.canales()["telegram"]
    if not tg:
        raise HTTPException(409, "Telegram no está configurado.")
    if servicio.activo():
        return {"nuevas": 0}
    nuevas = respuestas.procesar(tg)
    return {"nuevas": int(sum(nuevas.values())) if nuevas else 0}


# ------------------------------------------------------------------ lista de espera y cupos
@rutas.get("/cupos")
def cupos():
    def calcular():
        esp, rea = almacen.listar_espera(), almacen.listar_reasignaciones()
        activa = esp[esp["estado"].isin(["esperando", "ofrecido"])] if not esp.empty else esp
        return {"espera": nucleo.registros(activa), "reasignaciones": nucleo.registros(rea.head(200)),
                "libres": _liberables()}
    return {**nucleo.cache.obtener("cupos", calcular, ttl=10), "horas": _horas(parametros.cfg_activa()),
            "servicios": parametros.servicios()}


class Espera(BaseModel):
    id_paciente: str = Field(max_length=40)
    servicio: str = Field("", max_length=80)


@rutas.post("/cupos/espera")
def agregar_espera(e: Espera):
    id_paciente = _paciente(e.id_paciente)["id_paciente"]
    esp = almacen.listar_espera()
    if not esp.empty and ((esp["id_paciente"] == id_paciente) & (esp["servicio"] == e.servicio.strip())
                          & (esp["estado"] == "esperando")).any():
        raise HTTPException(409, "El paciente ya está en la lista de espera para esa especialidad.")
    return {"id_espera": almacen.agregar_espera(id_paciente, e.servicio.strip())}


@rutas.post("/cupos/espera/{id_espera}/retirar")
def retirar_espera(id_espera: str):
    if not almacen.paciente_de_espera(id_espera):
        raise HTTPException(404, "No figura en la lista de espera.")
    almacen.actualizar_espera(id_espera, "retirado")
    return {"retirado": True}


@rutas.post("/cupos/reasignar")
def reasignar():
    with despacho.OPERACION:
        ag, cfg = nucleo.agenda()
        canales = trabajador.SIN_ENVIOS if trabajador.modo_manual() else nucleo.canales()
        _, res = reasignacion.reasignar(ag, canales, _horas(cfg), datetime.now(), parametros.establecimiento())
    if not res.empty:
        res["fecha_cita"] = res["fecha_cita"].astype(str)
    return {"resultado": nucleo.registros(res)}
