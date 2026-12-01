"""Arranque en la nube (Render): la web, el bot y el planificador comparten un solo proceso.

Un solo proceso carga el modelo una vez (el plan gratuito tiene 512 MB). La web escucha en el puerto que indica la
plataforma (PORT) y los datos están en Postgres (DATABASE_URL), por lo que sobreviven a los reinicios del servidor.
"""
import os
import time

# El servidor trabaja en UTC: sin esto, desde las 19:00 de Perú "hoy" sería el día siguiente (citas, avisos y registros).
os.environ["TZ"] = os.getenv("ZONA_HORARIA", "<-05>5")      # formato POSIX de UTC−5, sin horario de verano
if hasattr(time, "tzset"):                                   # no existe en Windows, donde se usa la hora del equipo
    time.tzset()

import uvicorn  # noqa: E402

os.environ.setdefault("NOSHOW_BOT", "1")
os.environ.setdefault("NOSHOW_SIN_SHAP", "1")
uvicorn.run("api.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8501")), proxy_headers=True,
            forwarded_allow_ips="*", access_log=False)
