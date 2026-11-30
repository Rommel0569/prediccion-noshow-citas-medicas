"""Modo de acceso a la web: abierta para quien tenga el enlace, o con contraseña.

`acceso_libre: true` en config/establecimiento.yaml (o la variable ACCESO_LIBRE=1/0, que manda sobre el archivo) abre la web
sin contraseña aunque APP_PASSWORD esté definida. Es para demostraciones: con pacientes reales debe estar en false.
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
