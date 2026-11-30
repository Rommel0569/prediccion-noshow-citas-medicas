"""Modo de acceso a la web: con contraseña, o abierta para cualquiera que tenga el enlace.

`acceso_libre` en config/establecimiento.yaml (o la variable ACCESO_LIBRE=1/0, que manda sobre el archivo) abre la web sin
contraseña aunque APP_PASSWORD esté definida. Publicada así, no muestra teléfonos completos y limita las llamadas.
"""
import functools
import os

import yaml

from noshow.config import RAIZ


@functools.lru_cache(maxsize=1)
def _del_archivo():
    try:
        cfg = yaml.safe_load((RAIZ / "config" / "establecimiento.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return False
    return cfg.get("acceso_libre") is True


def libre():
    valor = os.getenv("ACCESO_LIBRE")
    return valor == "1" if valor else _del_archivo()


def clave():
    """Contraseña que se exige para entrar ("" = no se exige)."""
    return "" if libre() else os.getenv("APP_PASSWORD") or ""


def abierta_en_internet():
    return libre() and bool(os.getenv("RENDER_EXTERNAL_URL") or os.getenv("URL_PUBLICA"))


def telefono_visible(telefono):
    """El teléfono completo, u oculto salvo las tres últimas cifras si cualquiera en internet puede verlo."""
    if telefono and abierta_en_internet():
        return "•" * max(len(telefono) - 3, 0) + telefono[-3:]
    return telefono
