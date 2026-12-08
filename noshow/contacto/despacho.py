"""Plan y ejecución del contacto: convierte la agenda priorizada en envíos, llamadas y registro, según el canal
verificado de cada paciente (Telegram, SMS o llamada de Twilio, o el personal)."""
import re
import threading
from collections import Counter

import pandas as pd

from . import almacen, mensajes
from .canales import ErrorCanal

# Días antes de la cita desde los que corresponde contactar (72 h para confirmar, 48 h para recordar)
VENTANA_DIAS = {"confirmacion": 3, "recordatorio": 2, "llamada": 3, "visita": 5}
ETIQUETA_TIPO = {"confirmacion": "Confirmación", "recordatorio": "Recordatorio", "llamada": "Llamada", "visita": "Visita",
                 "consulta": "Consulta del paciente", "recordatorio_24h": "Recordatorio del día anterior"}
HORAS_ESCALAMIENTO = 48     # sin respuesta a la confirmación y a menos de estas horas: llamada (antes de liberar el cupo)
HORAS_PARA_RESPONDER = 12   # tiempo mínimo que se espera una respuesta antes de insistir o liberar el cupo
COLUMNAS = ["id_cita", "id_paciente", "tipo", "destino", "estado", "fecha_cita", "servicio", "dias", "nivel"]
_USUARIO_BOT = {}
OPERACION = threading.RLock()   # el planificador y la web comparten proceso: nunca contactan a la vez (evita duplicados)


def limpiar_id(x):
    return re.sub(r"\.0$", "", str(x))


def _tipo(fila):
    canal = fila["canal_accion"]
    if canal in ("llamada", "visita"):
        return canal
    if canal in ("whatsapp", "sms"):
        return "confirmacion" if fila["nivel"] in ("medio", "alto") else "recordatorio"
    return None


def _destino(tipo, id_pac, dest, canales, llamada_automatica, manual=False):
    """Canal por el que se contactará a este paciente según lo que tiene verificado."""
    if manual:
        return "Personal (manual)"
    telefono, telegram = dest.get((id_pac, "telefono")), dest.get((id_pac, "telegram"))
    if tipo == "visita":
        return "Personal (manual)"
    if tipo == "llamada":
        return "Llamada automática" if (llamada_automatica and telefono and canales.get("twilio")) else "Personal (manual)"
    if telegram and canales.get("telegram"):
        return "Telegram"
    if telefono:
        return "SMS" if canales.get("twilio") else "Personal (manual)"
    return "Sin destino registrado"


def plan(agenda, canales, referencia, ignorar_ventana=False, llamada_automatica=False, manual=False):
    """Una fila por contacto previsto, con su destino y si está listo para ejecutarse."""
    existentes = almacen.contactos_existentes()
    dest = almacen.destinatarios_activos()
    referencia = pd.Timestamp(referencia).normalize()
    filas = []
    for r in agenda.to_dict("records"):
        tipo = _tipo(r)
        if tipo is None:
            continue
        id_cita, id_pac = limpiar_id(r["id_cita"]), limpiar_id(r["id_paciente"])
        dias = (pd.Timestamp(r["fecha_cita"]).normalize() - referencia).days
        destino = _destino(tipo, id_pac, dest, canales, llamada_automatica, manual)
        if (id_cita, tipo) in existentes:
            estado = "Ya gestionado"
        elif dias < 0:
            estado = "Cita pasada"
        elif not ignorar_ventana and dias > VENTANA_DIAS[tipo]:
            estado = "Fuera de la ventana"
        elif destino == "Sin destino registrado":
            estado = "Sin destino"
        else:
            estado = "Listo"
        filas.append({"id_cita": id_cita, "id_paciente": id_pac, "tipo": tipo, "destino": destino, "estado": estado,
                      "fecha_cita": pd.Timestamp(r["fecha_cita"]), "servicio": r.get("servicio") or "",
                      "dias": dias, "nivel": r["nivel"]})
    return pd.DataFrame(filas, columns=COLUMNAS)


def esperado_lo_suficiente(contacto, ahora, horas=HORAS_PARA_RESPONDER):
    """¿Pasó el tiempo mínimo desde que el contacto salió, para que el paciente pudiera responder?"""
    salida = contacto.get("enviado_en") or contacto.get("creado")
    return isinstance(salida, str) and pd.Timestamp(ahora) - pd.Timestamp(salida) >= pd.Timedelta(hours=horas)


def plan_escalamiento(canales, ahora, horas=HORAS_ESCALAMIENTO, manual=False):
    """Pacientes que recibieron la confirmación, no respondieron y a quienes les falta poco: pasa a llamada."""
    cont = almacen.listar_contactos()
    if cont.empty:
        return pd.DataFrame(columns=COLUMNAS)
    existentes, dest = almacen.contactos_existentes(), almacen.destinatarios_activos()
    sel = cont[(cont["tipo"] == "confirmacion") & (cont["estado"] == "enviado") & cont["respuesta"].isna()]
    citas = almacen.citas_por_id() if len(sel) else {}
    filas = []
    for r in sel.to_dict("records"):
        cita = citas.get(r["id_cita"])
        if (cita and cita["estado"] != "agendada") or (r["id_cita"], "llamada") in existentes or not r["fecha_cita"]:
            continue
        if not esperado_lo_suficiente(r, ahora):
            continue
        inicio = pd.Timestamp(f"{str(r['fecha_cita'])[:10]} {(cita or {}).get('hora') or '08:00'}")
        faltan = (inicio - pd.Timestamp(ahora)).total_seconds() / 3600
        if 0 <= faltan <= horas:
            filas.append({"id_cita": r["id_cita"], "id_paciente": r["id_paciente"], "tipo": "llamada",
                          "destino": _destino("llamada", r["id_paciente"], dest, canales, True, manual), "estado": "Listo",
                          "fecha_cita": pd.Timestamp(r["fecha_cita"]), "servicio": (cita or {}).get("servicio") or "",
                          "dias": 0, "nivel": "alto"})
    return pd.DataFrame(filas, columns=COLUMNAS)


def plan_recordatorio_final(canales, ahora):
    """Segundo aviso, el día anterior, a quien ya fue contactado antes y mantiene su cita (haya confirmado o no)."""
    cont = almacen.listar_contactos()
    if cont.empty:
        return pd.DataFrame(columns=COLUMNAS)
    hoy = pd.Timestamp(ahora).normalize()
    previos = cont[cont["tipo"].isin(["confirmacion", "recordatorio", "llamada"]) & cont["estado"].isin(["enviado", "realizado"])
                   & (cont["creado"].str[:10] < str(hoy.date()))]
    existentes, dest = almacen.contactos_existentes(), almacen.destinatarios_activos()
    citas, liberadas = almacen.citas_por_id(), almacen.reasignaciones_vigentes()
    filas = []
    for id_cita in dict.fromkeys(previos["id_cita"]):
        cita = citas.get(id_cita)
        if not cita or cita["estado"] not in ("agendada", "confirmada") or id_cita in liberadas \
                or (id_cita, "recordatorio_24h") in existentes:
            continue
        if (pd.Timestamp(cita["fecha_cita"]) - hoy).days != 1:
            continue
        destino = _destino("recordatorio_24h", cita["id_paciente"], dest, canales, False)
        if destino == "Sin destino registrado":
            continue
        filas.append({"id_cita": id_cita, "id_paciente": cita["id_paciente"], "tipo": "recordatorio_24h", "destino": destino,
                      "estado": "Listo", "fecha_cita": pd.Timestamp(cita["fecha_cita"]), "servicio": cita["servicio"] or "",
                      "dias": 1, "nivel": ""})
    return pd.DataFrame(filas, columns=COLUMNAS)


def _enlace_bot(canales, id_paciente):
    """Enlace para que el paciente pase a Telegram (se incluye en el SMS cuando aún no lo usa)."""
    tg = canales.get("telegram")
    if not tg:
        return ""
    if "u" not in _USUARIO_BOT:
        _USUARIO_BOT["u"] = tg.info()["username"]
    return f"https://t.me/{_USUARIO_BOT['u']}?start={almacen.crear_vinculo(id_paciente)}"


def _texto_sms(tipo, f, servicio, establecimiento, enlace, hora=""):
    base = (mensajes.confirmacion if tipo == "confirmacion" else mensajes.recordatorio)(f, servicio, establecimiento, hora)
    return base + (f" Responda por Telegram: {enlace}" if enlace else " Si no puede asistir, comuníquese con admisión.")


def guion(tipo, fecha_cita, servicio, establecimiento, hora=""):
    """Texto que el personal puede leer o enviar cuando hace el contacto a mano."""
    fn = {"llamada": mensajes.llamada, "confirmacion": mensajes.confirmacion}.get(tipo, mensajes.recordatorio)
    return fn(fecha_cita, servicio, establecimiento, hora)


def ejecutar(plan_df, canales, establecimiento, limite=None):
    """Ejecuta los contactos listos: envía por los canales conectados y deja pendientes las gestiones del personal."""
    resumen, errores = Counter(), []
    dest = almacen.destinatarios_activos()
    listos = plan_df[plan_df["estado"] == "Listo"]
    if limite:
        listos = listos.head(int(limite))
    citas = almacen.citas_por_id() if len(listos) else {}
    for r in listos.to_dict("records"):
        tipo, f, s = r["tipo"], r["fecha_cita"], r["servicio"]
        hora = (citas.get(r["id_cita"]) or {}).get("hora") or ""
        base = (r["id_cita"], r["id_paciente"])
        try:
            if r["destino"] == "Personal (manual)":
                almacen.registrar_contacto(*base, tipo, tipo, f, "pendiente_manual")
                resumen["pendientes_manuales"] += 1
            elif r["destino"] == "Telegram":
                texto = (mensajes.confirmacion if tipo == "confirmacion" else mensajes.recordatorio)(f, s, establecimiento, hora)
                ref = canales["telegram"].enviar(dest[(r["id_paciente"], "telegram")], texto, mensajes.botones_cita(r["id_cita"]))
                almacen.registrar_contacto(*base, "telegram", tipo, f, "enviado", referencia=ref)
                resumen["enviados_telegram"] += 1
            elif r["destino"] == "SMS":
                enlace = "" if (r["id_paciente"], "telegram") in dest else _enlace_bot(canales, r["id_paciente"])
                ref = canales["twilio"].sms(dest[(r["id_paciente"], "telefono")], _texto_sms(tipo, f, s, establecimiento, enlace, hora))
                almacen.registrar_contacto(*base, "sms", tipo, f, "enviado", referencia=ref)
                resumen["enviados_sms"] += 1
            elif r["destino"] == "Llamada automática":
                ref = canales["twilio"].llamar(dest[(r["id_paciente"], "telefono")], mensajes.llamada(f, s, establecimiento, hora))
                almacen.registrar_contacto(*base, "llamada", tipo, f, "enviado", referencia=ref)
                resumen["llamadas_automaticas"] += 1
        except ErrorCanal as e:
            almacen.registrar_contacto(*base, r["destino"], tipo, f, "error", error=str(e))
            resumen["errores"] += 1
            errores.append(str(e))
            # un canal que falla no deja al paciente sin contacto: la llamada automática pasa de inmediato al personal y
            # los mensajes, tras 3 intentos fallidos
            if r["destino"] == "Llamada automática" or almacen.contar_errores(r["id_cita"], tipo) >= 3:
                almacen.registrar_contacto(*base, "llamada" if tipo == "llamada" else "personal", tipo, f, "pendiente_manual",
                                           referencia="Falló el canal automático: gestionar manualmente")
                resumen["derivados_al_personal"] += 1
    resumen["omitidos"] = int((plan_df["estado"] != "Listo").sum())
    return dict(resumen), errores

