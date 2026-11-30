"""Enciende todo el sistema en este equipo con un solo comando: la web y, si hay token, el bot de Telegram.

Ejecutar:  python iniciar.py        (Ctrl+C detiene todo)   ->  http://localhost:8501
Para abrir solo la web sin atender al bot (p. ej. porque ya hay un despliegue atendiéndolo): python iniciar.py --sin-bot
"""
import os
import sys

import uvicorn

if "--sin-bot" not in sys.argv:
    os.environ.setdefault("NOSHOW_BOT", "1")
uvicorn.run("api.main:app", host="127.0.0.1", port=int(os.getenv("PORT", "8501")), log_level="warning")
