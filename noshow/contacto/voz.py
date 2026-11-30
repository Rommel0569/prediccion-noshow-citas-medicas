"""Mensaje hablado de las llamadas (TwiML) y la dirección firmada con la que Twilio lo pide a esta web.

Twilio no recibe el texto en la orden de llamada (la cuenta de prueba no lo admite): pide las instrucciones a una
dirección de la web. El texto viaja en la dirección, firmado con una clave que solo conoce el servidor, así nadie
puede hacer que la web diga otra cosa. No lleva datos del paciente: solo establecimiento, fecha y especialidad.
"""
import base64
import hashlib
import hmac
import time
from xml.sax.saxutils import escape, quoteattr

import yaml

from ..config import RAIZ

RUTA = "/api/voz"
VIGENCIA = 24 * 3600


def _ajustes():
    try:
        cfg = yaml.safe_load((RAIZ / "config" / "establecimiento.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    ll = cfg.get("llamada") or {}
    return ll.get("voz", "Polly.Mia"), ll.get("idioma", "es-MX")


def twiml(texto):
    """El mensaje se dice dos veces: la cuenta de prueba antepone un aviso y el paciente puede perder el comienzo."""
    voz, idioma = _ajustes()
    frase = f"<Say voice={quoteattr(voz)} language={quoteattr(idioma)}>{escape(texto)}</Say>"
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Pause length="1"/>{frase}<Pause length="1"/>{frase}</Response>'


def _firma(carga, clave):
    return hmac.new(("voz:" + clave).encode(), carga.encode(), hashlib.sha256).hexdigest()


def direccion(base, texto, clave, ahora=None):
    vence = int(ahora or time.time()) + VIGENCIA
    carga = base64.urlsafe_b64encode(f"{vence}|{texto}".encode()).decode()
    return f"{base.rstrip('/')}{RUTA}/{carga}.{_firma(carga, clave)}"


def leer(token, clave, ahora=None):
    """Texto del mensaje si la firma es válida y no venció; si no, None."""
    carga, _, firma = token.partition(".")
    if not clave or not hmac.compare_digest(firma.encode(), _firma(carga, clave).encode()):
        return None
    vence, _, texto = base64.urlsafe_b64decode(carga.encode()).decode().partition("|")
    return texto if int(vence) >= (ahora or time.time()) else None
