"""Conectores de los canales de contacto: Telegram (envío y recepción de respuestas) y Twilio (SMS y llamadas).

Las credenciales se leen de variables de entorno o de config/canales.local.yaml (fuera del repositorio).
"""
import os

import requests
import yaml

from ..config import RAIZ
from . import voz

TIEMPO_ESPERA = 15


def _sin_secretos(error, *secretos):
    """Texto del error sin credenciales (las URL de Telegram contienen el token)."""
    texto = str(error)
    for s in secretos:
        if s:
            texto = texto.replace(s, "***")
    return texto


class ErrorCanal(Exception):
    """Fallo al usar un canal (red, credenciales o rechazo del proveedor)."""


class Telegram:
    nombre = "telegram"

    def __init__(self, token, base="https://api.telegram.org"):
        self.token, self.base = token, base.rstrip("/")

    def _llamar(self, metodo, **datos):
        try:
            r = requests.post(f"{self.base}/bot{self.token}/{metodo}", json=datos,
                              timeout=TIEMPO_ESPERA + datos.get("timeout", 0))
            j = r.json()
        except (requests.RequestException, ValueError) as e:
            raise ErrorCanal(f"Telegram: {_sin_secretos(e, self.token)}") from None      # el token nunca debe llegar a los registros
        if not j.get("ok"):
            raise ErrorCanal(f"Telegram: {j.get('description', r.status_code)}")
        return j["result"]

    def info(self):
        return self._llamar("getMe")

    def enviar(self, chat_id, texto, botones=None, teclado=None):
        """Envía un mensaje; `botones` es una lista de filas de (texto, callback_data) y `teclado` un reply_markup
        propio (por ejemplo, pedir el contacto). Devuelve el id del mensaje."""
        datos = {"chat_id": chat_id, "text": texto}
        if teclado:
            datos["reply_markup"] = teclado
        elif botones:
            datos["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in fila] for fila in botones]}
        return str(self._llamar("sendMessage", **datos)["message_id"])

    def actualizaciones(self, offset=None, espera=0):
        """Novedades del bot; con `espera` > 0 la consulta queda abierta hasta que llegue algo (sondeo largo)."""
        datos = {"timeout": int(espera), "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            datos["offset"] = offset
        return self._llamar("getUpdates", **datos)

    def configurar_bot(self, descripcion, comandos):
        self._llamar("setMyDescription", description=descripcion)
        self._llamar("setMyCommands", commands=[{"command": c, "description": d} for c, d in comandos])

    def responder_callback(self, id_callback, texto):
        self._llamar("answerCallbackQuery", callback_query_id=id_callback, text=texto)


class Twilio:
    nombre = "twilio"

    def __init__(self, sid, token, desde, base="https://api.twilio.com", plantilla_sms=None, url_llamada=None,
                 url_publica=None):
        self.sid, self.token, self.desde, self.base = sid, token, desde, base.rstrip("/")
        self.url_llamada = url_llamada          # dirección fija con instrucciones de voz (TwiML) ya publicadas
        self.url_publica = url_publica          # dirección de esta web: entrega el mensaje de cada llamada en español
        self.plantilla_sms = plantilla_sms      # cuenta de prueba: solo admite plantillas predefinidas (el texto lo fija Twilio)

    def _pedir(self, metodo, recurso, datos=None):
        try:
            r = requests.request(metodo, f"{self.base}/2010-04-01/Accounts/{self.sid}/{recurso}.json", data=datos,
                                 auth=(self.sid, self.token), timeout=TIEMPO_ESPERA)
            j = r.json()
        except (requests.RequestException, ValueError) as e:
            raise ErrorCanal(f"Twilio: {_sin_secretos(e, self.token, self.sid)}") from None
        if r.status_code >= 300:
            raise ErrorCanal(f"Twilio: {j.get('message', r.status_code)}")
        return j

    def _crear(self, recurso, datos):
        return self._pedir("POST", recurso, datos)["sid"]

    @staticmethod
    def _es_restriccion_prueba(e):
        m = str(e).lower()
        return "trial" in m or "disallowed parameters" in m

    def sms(self, a, texto):
        try:
            return self._crear("Messages", {"To": a, "From": self.desde, "Body": self.plantilla_sms or texto})
        except ErrorCanal as e:
            if self.plantilla_sms or not self._es_restriccion_prueba(e):
                raise
            # cuenta de prueba: no admite texto propio; reintenta con la plantilla predefinida de Twilio
            self.plantilla_sms = "sms_appointment_reminders"
            return self._crear("Messages", {"To": a, "From": self.desde, "Body": self.plantilla_sms})

    def llamar(self, a, texto):
        """Llamada con un mensaje hablado (sin captura de respuesta).

        En orden: la dirección de esta web (mensaje propio, también con cuenta de prueba), una dirección fija
        (`url_llamada`) o las instrucciones en línea (requieren cuenta de pago)."""
        datos = {"To": a, "From": self.desde}
        if self.url_publica:
            return self._crear("Calls", {**datos, "Url": voz.direccion(self.url_publica, texto, self.token)})
        if self.url_llamada:
            return self._crear("Calls", {**datos, "Url": self.url_llamada})
        try:
            return self._crear("Calls", {**datos, "Twiml": voz.twiml(texto)})
        except ErrorCanal as e:
            if self._es_restriccion_prueba(e):
                raise ErrorCanal("Twilio (cuenta de prueba): desde este equipo no se puede llamar con mensaje propio. "
                                 "Use la web publicada o marque desde su teléfono.") from None
            raise

    def estado_llamada(self, sid):
        """(estado, segundos) de una llamada: queued, ringing, in-progress, completed, busy, no-answer, failed, canceled."""
        j = self._pedir("GET", f"Calls/{sid}")
        return j.get("status", ""), int(j.get("duration") or 0)


def _twilio_activo():
    """TWILIO_ACTIVO (1/0) manda sobre `twilio_activo` de config/establecimiento.yaml; si no se indica, está activo."""
    valor = os.getenv("TWILIO_ACTIVO")
    if valor:
        return valor == "1"
    try:
        cfg = yaml.safe_load((RAIZ / "config" / "establecimiento.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return True
    return cfg.get("twilio_activo") is not False


def cargar_canales():
    """{'telegram': Telegram|None, 'twilio': Twilio|None} según las credenciales disponibles."""
    cfg = {}
    ruta = RAIZ / "config" / "canales.local.yaml"
    if ruta.exists():
        cfg = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    tg, tw = cfg.get("telegram") or {}, cfg.get("twilio") or {}
    token = os.getenv("TELEGRAM_BOT_TOKEN") or tg.get("token")
    base = os.getenv("TELEGRAM_API_BASE") or tg.get("base_url") or "https://api.telegram.org"
    sid = os.getenv("TWILIO_ACCOUNT_SID") or tw.get("account_sid")
    auth = os.getenv("TWILIO_AUTH_TOKEN") or tw.get("auth_token")
    desde = os.getenv("TWILIO_FROM") or tw.get("desde")
    base_tw = os.getenv("TWILIO_API_BASE") or tw.get("base_url") or "https://api.twilio.com"
    return {
        "telegram": Telegram(token, base) if token else None,
        "twilio": Twilio(sid, auth, desde, base_tw, os.getenv("TWILIO_PLANTILLA_SMS") or tw.get("plantilla_sms"),
                       os.getenv("TWILIO_URL_LLAMADA") or tw.get("url_llamada"),
                       os.getenv("URL_PUBLICA") or tw.get("url_publica") or os.getenv("RENDER_EXTERNAL_URL"))
        if sid and auth and desde and _twilio_activo() else None,
    }






