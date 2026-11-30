"""Arranque en la nube (Render): la web, el bot y el planificador comparten un solo proceso.

Un solo proceso carga el modelo una vez (el plan gratuito tiene 512 MB). La web escucha en el puerto que indica la
plataforma (PORT) y los datos están en Postgres (DATABASE_URL), por lo que sobreviven a los reinicios del servidor.
"""
import os

import uvicorn

os.environ.setdefault("NOSHOW_BOT", "1")
os.environ.setdefault("NOSHOW_SIN_SHAP", "1")
uvicorn.run("api.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8501")), proxy_headers=True,
            forwarded_allow_ips="*", access_log=False)
