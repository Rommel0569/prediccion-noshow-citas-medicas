"""Pruebas automáticas (sin red ni credenciales): python -m pruebas.probar_<nombre>"""

import os

os.environ.setdefault("TWILIO_ACTIVO", "1")      # las pruebas usan un Twilio simulado
