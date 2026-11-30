"""Rutas de operación diaria: panel, admisión, programación, citas, agenda, contactos y cupos."""
from collections import Counter
from datetime import date, datetime
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from noshow import NOMBRES_LEGIBLES, parametros
from noshow.contacto import almacen, despacho, reasignacion, respuestas, servicio
from noshow.contacto.canales import ErrorCanal
from noshow.cupos import generar_lista_espera, liberar_y_reasignar, simular_confirmacion
from noshow.impacto import resumen_agenda
from noshow.recomendacion import recomendar

from . import nucleo

rutas = APIRouter()
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MAX_CSV = 5 * 1024 * 1024


def _id(texto):
    texto = str(texto).strip()
    if not 1 <= len(texto) <= 40:
        raise HTTPException(422, "Ingrese un N.° de historia clínica válido.")
    return texto


def _csv(df, nombre):
    seguro = df.copy()
    for col in seguro.select_dtypes(include="object"):          # evita fórmulas al abrir en una hoja de cálculo
        seguro[col] = seguro[col].map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" else v)
    return Response(seguro.to_csv(index=False).encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


async def leer_csv(request):
    contenido = bytearray()
    async for trozo in request.stream():
        contenido += trozo
        if len(contenido) > MAX_CSV:
            raise HTTPException(413, "El archivo supera los 5 MB.")
    if not contenido:
        raise HTTPException(422, "El archivo está vacío.")
    return bytes(contenido)


# ------------------------------------------------------------------ estado general
@rutas.get("/estado")
def estado():
    def calcular():
        s = nucleo.sistema()
        c = nucleo.canales()
        elegido = s.info["modelo_elegido"]
        return {"modelo": elegido, "auc": s.info["prueba"][elegido]["auc"],
                "canales": {"telegram": bool(c["telegram"]), "twilio": bool(c["twilio"])},
                "bot_activo": servicio.activo(), "en_nube": nucleo.en_nube(),
                "establecimiento": parametros.establecimiento()}
    return nucleo.cache.obtener("estado", calcular, ttl=15)


@rutas.get("/catalogos")
def catalogos():
    s = nucleo.sistema()
    return {"zonas": sorted(s.codificador.tasas_), "servicios": parametros.servicios(), "ejemplos": nucleo.ejemplos(),
            "especialidades_modelo": sorted(s.cod_servicio.tasas_) if "tasa_servicio" in s.variables else [],
            "usa_turno": "turno_tarde" in s.variables}


# ------------------------------------------------------------------ agenda
def _vista_agenda(ag):
    v = ag.reindex(columns=["id_cita", "fecha_cita", "edad", "dias_anticipacion", "faltas_previas", "probabilidad",
                            "nivel", "canal_accion", "canal_disponible", "momento", "costo"])
    v["id_cita"] = v["id_cita"].astype(str).str.replace(r"\.0$", "", regex=True)
    return v


def _agenda(fuente):
    ag, cfg, fuente, nombre = nucleo.agenda(fuente)
    return ag, cfg, {"fuente": fuente, "fuente_nombre": nombre}


@rutas.get("/panel")
def panel(fuente: str = ""):
    ag, cfg, meta = _agenda(fuente)
    if ag.empty:
        return {**meta, "vacia": True}
    r = resumen_agenda(ag, {}, cfg)
    return {**meta, "vacia": False, "resumen": r,
            "capacidad": cfg["niveles"]["alto_percentil"], "valor_consulta": cfg["costos"]["valor_consulta"],
            "prioridad": nucleo.registros(_vista_agenda(ag[ag["prioridad_llamada"]].head(10)))}


def _filtrar(ag, niveles, acciones, buscar):
    v = _vista_agenda(ag)
    if niveles:
        v = v[v["nivel"].isin(niveles.split(","))]
    if acciones:
        v = v[v["canal_accion"].isin(acciones.split(","))]
    if buscar.strip():
        v = v[v["id_cita"].str.contains(buscar.strip(), case=False, regex=False)]
    return v


@rutas.get("/agenda")
def ver_agenda(fuente: str = "", niveles: str = "", acciones: str = "", buscar: str = Query("", max_length=40),
               pagina: int = Query(1, ge=1), por_pagina: int = Query(50, ge=10, le=200)):
    ag, cfg, meta = _agenda(fuente)
    if ag.empty:
        return {**meta, "vacia": True}
    v = _filtrar(ag, niveles, acciones, buscar)
    paginas = max(1, -(-len(v) // por_pagina))
    pagina = min(pagina, paginas)
    return {**meta, "vacia": False, "total": len(ag), "filtradas": len(v), "pagina": pagina, "paginas": paginas,
            "capacidad": cfg["niveles"]["alto_percentil"], "canal_simulado": bool(ag["canal_simulado"].any()),
            "acciones": {k: int(n) for k, n in ag["canal_accion"].value_counts().items()},
            "filas": nucleo.registros(v.iloc[(pagina - 1) * por_pagina: pagina * por_pagina])}


@rutas.get("/agenda/csv")
def exportar_agenda(fuente: str = "", niveles: str = "", acciones: str = "", buscar: str = ""):
    ag, _, _ = _agenda(fuente)
    if ag.empty:
        raise HTTPException(404, "No hay citas para exportar.")
    return _csv(_filtrar(ag, niveles, acciones, buscar), "agenda_priorizada.csv")


@rutas.post("/agenda/archivo")
async def cargar_agenda(request: Request, nombre: str = Query("agenda.csv", max_length=120)):
    contenido = await leer_csv(request)
    try:
        clave, n = await run_in_threadpool(nucleo.guardar_archivo, nombre, contenido)
    except ValueError as e:
        raise HTTPException(422, f"El archivo no tiene el formato esperado. {e}") from None
    return {"fuente": f"archivo:{clave}", "nombre": nombre, "citas": n}


class Envio(BaseModel):
    fuente: str = Field("", max_length=40)
    referencia: date
    limite: int = Field(25, ge=1, le=5000)
    ignorar_ventana: bool = False
    llamada_automatica: bool = False
    autoriza: bool = False


def _plan(p: Envio):
    ag, _, _ = _agenda(p.fuente)
    c = nucleo.canales()
    if ag.empty:
        return pd.DataFrame(columns=despacho.COLUMNAS), c
    return despacho.plan(ag, c, p.referencia, p.ignorar_ventana, p.llamada_automatica and bool(c["twilio"])), c


@rutas.post("/agenda/plan")
def plan_de_contactos(p: Envio):
    prog, c = _plan(p)
    listos = prog[prog["estado"] == "Listo"]
    resumen = Counter(zip(prog["tipo"], prog["estado"]))
    detalle = pd.concat([listos, prog[prog["estado"] != "Listo"]]).head(100)
    return {"hay_canales": any(c.values()), "twilio": bool(c["twilio"]), "total": len(prog), "listos": len(listos),
            "destinos": {k: int(n) for k, n in listos["destino"].value_counts().items()},
            "resumen": [{"tipo": despacho.ETIQUETA_TIPO[t], "estado": e, "cantidad": n} for (t, e), n in resumen.items()],
            "detalle": nucleo.registros(detalle.drop(columns=["servicio", "dias"]))}


@rutas.post("/agenda/ejecutar")
def ejecutar_contactos(p: Envio):
    if not p.autoriza:
        raise HTTPException(422, "Confirme el envío a pacientes con consentimiento registrado.")
    with despacho.OPERACION:
        prog, c = _plan(p)
        resultado, errores = despacho.ejecutar(prog, c, parametros.establecimiento(), p.limite)
    return {"resultado": resultado, "errores": errores[:5]}


# ------------------------------------------------------------------ admisión
class Paciente(BaseModel):
    id_paciente: str = Field(max_length=40)
    edad: int = Field(ge=0, le=110)
    zona: str = Field("", max_length=80)
    telefono: str = Field(max_length=30)
    subsidio: bool = False
    hipertension: bool = False
    diabetes: bool = False
    consentimiento: bool = False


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
        if not p.empty:
            p["telefono"] = p["telefono"].map(lambda t: "•" * max(len(t) - 3, 0) + t[-3:] if t else "")
        return nucleo.registros(p)
    return {"pacientes": nucleo.cache.obtener("pacientes", calcular, ttl=4),
            "telegram": bool(nucleo.canales()["telegram"]), "bot_activo": servicio.activo()}


@rutas.post("/pacientes")
def registrar_paciente(p: Paciente):
    id_paciente = _id(p.id_paciente)
    digitos = "".join(ch for ch in p.telefono if ch.isdigit())
    if not 9 <= len(digitos) <= 15:
        raise HTTPException(422, "Ingrese un teléfono válido (9 dígitos o con prefijo de país).")
    if not p.consentimiento:
        raise HTTPException(422, "Se requiere el consentimiento del paciente para continuar.")
    telefono = "+" + digitos if len(digitos) > 9 else "+51" + digitos
    almacen.registrar_paciente(id_paciente, p.edad, p.zona, p.subsidio, p.hipertension, p.diabetes, telefono, True)
    almacen.registrar_destinatario(id_paciente, "telefono", telefono)     # con su consentimiento pasa a ser canal
    tg, vinculo, aviso = nucleo.canales()["telegram"], None, None
    if tg:
        try:
            vinculo = _enlace(id_paciente, tg)
        except ErrorCanal as e:
            aviso = str(e)
    return {"id_paciente": id_paciente, "vinculo": vinculo, "aviso": aviso}


@rutas.post("/pacientes/{id_paciente}/enlace")
def nuevo_enlace(id_paciente: str):
    tg = nucleo.canales()["telegram"]
    if not tg:
        raise HTTPException(409, "Telegram no está configurado.")
    if not almacen.obtener_paciente(id_paciente):
        raise HTTPException(404, "El paciente no está registrado.")
    return _enlace(id_paciente, tg)


# ------------------------------------------------------------------ programación de citas
@rutas.get("/pacientes/{id_paciente}/ficha")
def ficha(id_paciente: str, fecha_cita: date):
    id_paciente = _id(id_paciente)
    return {"ficha": nucleo.datos_del_paciente(id_paciente, fecha_cita),
            "registrado": bool(almacen.obtener_paciente(id_paciente))}


class Caso(BaseModel):
    fecha_registro: date
    fecha_cita: date
    edad: int = Field(ge=0, le=110)
    faltas_previas: int = Field(0, ge=0, le=500)
    zona: str = Field("", max_length=80)
    canal_disponible: Literal["whatsapp", "sms_voz", "ninguno"] = "whatsapp"
    subsidio: bool = False
    hipertension: bool = False
    diabetes: bool = False
    servicio: str = Field("", max_length=80)
    turno_tarde: bool = False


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


@rutas.post("/evaluar")
def evaluar(c: Caso):
    if c.fecha_cita < c.fecha_registro:
        raise HTTPException(422, "La fecha de la cita no puede ser anterior a la fecha de registro.")
    s, cfg = nucleo.sistema(), parametros.cfg_activa()
    caso = pd.DataFrame([{
        "id_cita": "CASO", "id_paciente": "CASO", "fecha_registro": pd.Timestamp(c.fecha_registro),
        "fecha_cita": pd.Timestamp(c.fecha_cita), "dias_anticipacion": (c.fecha_cita - c.fecha_registro).days,
        "dia_semana": c.fecha_cita.weekday(), "edad": c.edad, "zona": c.zona.upper(), "subsidio": int(c.subsidio),
        "hipertension": int(c.hipertension), "diabetes": int(c.diabetes), "faltas_previas": c.faltas_previas,
        "canal_disponible": c.canal_disponible, "servicio": c.servicio, "turno_tarde": int(c.turno_tarde)}])
    p = s.probabilidad(caso)
    r = recomendar(caso, p, s.nivel(p), cfg, s.info).iloc[0]
    try:
        factores = [_factor(*f) for f in nucleo.explicador().explicar(caso)[0]]
    except Exception:                       # la explicación no debe impedir usar la predicción
        factores = []
    return {"probabilidad": float(p[0]), "nivel": str(r["nivel"]),
            "con_intervencion": float(r["probabilidad_con_intervencion"]), "dias": (c.fecha_cita - c.fecha_registro).days,
            "accion": r["accion"], "canal": r["canal_accion"], "momento": r["momento"], "costo": float(r["costo"]),
            "cortes": s.cortes, "factores": factores}


class Cita(BaseModel):
    id_paciente: str = Field(max_length=40)
    fecha_cita: date
    fecha_registro: date
    servicio: str = Field(max_length=80)
    turno: Literal["Mañana", "Tarde"] = "Mañana"


@rutas.post("/citas")
def agendar(c: Cita):
    id_paciente = _id(c.id_paciente)
    if not almacen.obtener_paciente(id_paciente):
        raise HTTPException(409, "Para agendar, el paciente debe estar registrado en Admisión de pacientes.")
    if c.fecha_cita < c.fecha_registro:
        raise HTTPException(422, "La fecha de la cita no puede ser anterior a la fecha de registro.")
    return {"id_cita": almacen.agendar_cita(id_paciente, c.fecha_cita, c.servicio, c.turno, c.fecha_registro)}


@rutas.get("/citas")
def citas():
    def calcular():
        df = almacen.listar_citas()
        conteo = df["estado"].value_counts().to_dict() if not df.empty else {}
        hoy = str(date.today())
        vencidas = df[df["estado"].isin(["agendada", "confirmada"]) & (df["fecha_cita"] <= hoy)] if not df.empty else df
        return {"total": len(df), "conteo": {k: int(v) for k, v in conteo.items()},
                "vencidas": nucleo.registros(vencidas.head(200)), "citas": nucleo.registros(df.head(500))}
    return nucleo.cache.obtener(("citas", str(date.today())), calcular)


class Asistencia(BaseModel):
    id_cita: str = Field(max_length=40)
    asistio: bool


@rutas.post("/citas/asistencia")
def asistencia(resultados: list[Asistencia]):
    for r in resultados[:500]:
        almacen.registrar_asistencia(r.id_cita, r.asistio)
    return {"guardados": len(resultados[:500])}


# ------------------------------------------------------------------ registro de contactos
@rutas.get("/contactos")
def contactos():
    def calcular():
        df = almacen.listar_contactos()
        env = df[df["estado"].isin(["enviado", "realizado"])] if not df.empty else df
        resp = env["respuesta"].fillna("") if not env.empty else pd.Series(dtype=str)
        pend = almacen.pendientes_manuales()
        if not pend.empty:
            dest = almacen.destinatarios_activos()
            pend["telefono"] = [dest.get((i, "telefono"), "") for i in pend["id_paciente"]]
        return {"kpis": {"realizados": len(env), "con_respuesta": int((resp != "").sum()),
                         "confirmaron": int((resp == "confirmo").sum()), "cancelaron": int((resp == "cancelo").sum()),
                         "reprogramaron": int((resp == "reprogramo").sum()),
                         "pendientes": int((df["estado"] == "pendiente_manual").sum()) if not df.empty else 0},
                "pendientes": nucleo.registros(pend), "total": len(df), "historial": nucleo.registros(df.head(300))}
    datos = nucleo.cache.obtener("contactos", calcular, ttl=8)
    return {**datos, "bot_activo": servicio.activo(), "telegram": bool(nucleo.canales()["telegram"])}


@rutas.get("/contactos/csv")
def exportar_contactos():
    return _csv(almacen.listar_contactos(), "registro_contactos.csv")


class Resultado(BaseModel):
    id: int
    respuesta: Literal["confirmo", "cancelo", "reprogramo", "sin_respuesta"]


@rutas.post("/contactos/resultados")
def resultados_manuales(resultados: list[Resultado]):
    for r in resultados[:500]:
        almacen.registrar_resultado_manual(r.id, r.respuesta)
    return {"guardados": len(resultados[:500])}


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


# ------------------------------------------------------------------ cupos
def _horas(cfg):
    return cfg.get("reasignacion", {}).get("horas_limite_confirmacion", 24)


@rutas.get("/cupos")
def cupos():
    def calcular():
        esp, rea = almacen.listar_espera(), almacen.listar_reasignaciones()
        n = len(rea)
        return {"espera": nucleo.registros(esp), "reasignaciones": nucleo.registros(rea.head(300)),
                "hay_registro": not almacen.listar_contactos().empty,
                "kpis": {"liberados": n,
                         "reasignados": int(rea["estado"].isin(["ofrecida", "asignada_manual", "aceptada"]).sum()) if n else 0,
                         "aceptados": int((rea["estado"] == "aceptada").sum()) if n else 0}}
    return {**nucleo.cache.obtener("cupos", calcular, ttl=8), "horas": _horas(parametros.cfg_activa()),
            "servicios": parametros.servicios()}


class Espera(BaseModel):
    id_paciente: str = Field(max_length=40)
    servicio: str = Field("", max_length=80)


@rutas.post("/cupos/espera")
def agregar_espera(e: Espera):
    return {"id_espera": almacen.agregar_espera(_id(e.id_paciente), e.servicio.strip())}


@rutas.get("/cupos/liberables")
def liberables(referencia: datetime, fuente: str = ""):
    ag, cfg, _ = _agenda(fuente)
    lib = reasignacion.cupos_liberables(ag, _horas(cfg), referencia.replace(tzinfo=None))
    lib["fecha_cita"] = lib["fecha_cita"].astype(str)
    return {"cupos": nucleo.registros(lib)}


class Reasignar(BaseModel):
    fuente: str = Field("", max_length=40)
    referencia: datetime


@rutas.post("/cupos/reasignar")
def reasignar(r: Reasignar):
    with despacho.OPERACION:
        ag, cfg, _ = _agenda(r.fuente)
        _, res = reasignacion.reasignar(ag, nucleo.canales(), _horas(cfg), r.referencia.replace(tzinfo=None),
                                        parametros.establecimiento())
    if not res.empty:
        res["fecha_cita"] = res["fecha_cita"].astype(str)
    return {"resultado": nucleo.registros(res)}


@rutas.get("/cupos/simulacion")
def simulacion(fuente: str = "", n: int = Query(150, ge=0, le=500)):
    ag, cfg, meta = _agenda(fuente)
    if ag.empty:
        return {**meta, "vacia": True}

    def calcular():
        servicios = ag["servicio"].dropna().unique() if "servicio" in ag else None
        tabla, res = liberar_y_reasignar(simular_confirmacion(ag), generar_lista_espera(n, servicios))
        if not tabla.empty:
            tabla = tabla.head(100).copy()
            tabla["id_cita"] = tabla["id_cita"].astype(str).str.replace(r"\.0$", "", regex=True)
        return {"resumen": res, "impacto": resumen_agenda(ag, res, cfg), "detalle": nucleo.registros(tabla)}
    huella = (meta["fuente"], n, len(ag), float(ag["probabilidad"].sum()), float(ag["costo"].sum()))
    return {**meta, "vacia": False, **nucleo.cache.obtener(("simulacion", *huella), calcular, ttl=3600, version=0)}
