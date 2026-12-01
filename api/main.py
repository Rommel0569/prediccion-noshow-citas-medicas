"""Aplicación web: API (FastAPI) y entrega de la interfaz React ya compilada (web/dist).

Ejecutar:  python iniciar.py     (local)   ·   python iniciar_nube.py   (despliegue)
"""
import hashlib
import hmac
import logging
import re
import sqlite3
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from noshow.config import RAIZ
from noshow.contacto import voz
from noshow.contacto.canales import ErrorCanal

from . import acceso, informe, nucleo, operacion

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
DIST = RAIZ / "web" / "dist"
COOKIE, DURACION = "sesion", 12 * 3600


# ------------------------------------------------------------------ acceso
def _firma(vence):
    llave = hashlib.sha256(b"sesion:" + acceso.clave().encode()).digest()     # cambiar la contraseña cierra las sesiones
    return hmac.new(llave, str(vence).encode(), hashlib.sha256).hexdigest()


def autenticado(request: Request):
    if not acceso.clave():
        return True
    vence, _, firma = request.cookies.get(COOKIE, "").partition(".")
    return vence.isdigit() and int(vence) > time.time() and hmac.compare_digest(firma, _firma(vence))


def requiere_sesion(request: Request):
    if not autenticado(request):
        raise HTTPException(401, "Inicie sesión para continuar.")


_fallos = defaultdict(deque)
_todos = deque()


class Acceso(BaseModel):
    clave: str = Field(max_length=200)


publico = APIRouter(prefix="/api")


@publico.get("/salud")
def salud():
    return {"ok": True}


@publico.get("/sesion")
def ver_sesion(request: Request):
    return {"requiere": bool(acceso.clave()), "autenticado": autenticado(request)}


@publico.post("/sesion")
def iniciar_sesion(datos: Acceso, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    cola = _fallos[ip]
    while cola and cola[0] < time.time() - 300:
        cola.popleft()
    while _todos and _todos[0] < time.time() - 300:
        _todos.popleft()
    if len(cola) >= 10 or len(_todos) >= 200:       # el segundo tope vale aunque se falsifique la dirección
        raise HTTPException(429, "Demasiados intentos. Espere unos minutos.")
    if not hmac.compare_digest(datos.clave.encode(), acceso.clave().encode()):
        cola.append(time.time())
        _todos.append(time.time())
        time.sleep(0.5)
        raise HTTPException(401, "Contraseña incorrecta.")
    vence = int(time.time()) + DURACION
    response.set_cookie(COOKIE, f"{vence}.{_firma(vence)}", max_age=DURACION, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return {"autenticado": True}


@publico.delete("/sesion")
def cerrar_sesion(response: Response):
    response.delete_cookie(COOKIE)
    return {"autenticado": False}


# ------------------------------------------------------------------ voz de las llamadas
@publico.api_route("/voz/{token}", methods=["GET", "POST"])
def mensaje_de_voz(token: str):
    """Twilio pide aquí lo que debe decir en cada llamada. Es pública, pero solo responde a direcciones firmadas."""
    tw = nucleo.canales()["twilio"]
    try:
        texto = voz.leer(token, tw.token) if tw else None
    except ValueError:
        texto = None
    if texto is None:
        raise HTTPException(404, "Mensaje no disponible.")
    return Response(voz.twiml(texto), media_type="application/xml")


# ------------------------------------------------------------------ aplicación
@asynccontextmanager
async def ciclo_de_vida(_):
    nucleo.iniciar_servicios()
    yield


app = FastAPI(title="Gestión de Inasistencias", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.middleware("http")
async def cabeceras(request: Request, seguir):
    r = await seguir(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(ErrorCanal)
async def error_de_canal(_, e):
    return JSONResponse({"detail": str(e)}, status_code=502)     # el texto ya viene sin credenciales


def _motivo(error):
    """Causa de un fallo de la base, sin la cadena de conexión, direcciones ni nombres de usuario."""
    texto = " ".join(str(error).split())
    for patron in (r"postgres(?:ql)?://\S+", r"[\w-]+(?:\.[\w-]+)*\.(?:tech|com|net|io|aws)\b", r"\b\d{1,3}(?:\.\d{1,3}){3}\b",
                   r"\b[0-9a-f]{1,4}(?::[0-9a-f]{0,4}){3,}"):
        texto = re.sub(patron, "***", texto)
    texto = re.sub(r"\b(user|role|database|endpoint)([ =]+)['\"]?[\w-]+['\"]?", r"\1\2***", texto, flags=re.I)
    # con varios intentos de conexión (uno por dirección), lo útil es lo que respondió el servidor, no las rutas sin red
    intentos = re.split(r" - host: ", texto)
    utiles = [re.sub(r"^.*?failed: ", "", i) for i in intentos if "Network is unreachable" not in i and "failures were" not in i]
    return " | ".join(dict.fromkeys(utiles or [texto]))[:600]


async def error_de_base(_, e):
    logging.getLogger("noshow").error("Base de datos: %s: %s", type(e).__name__, _motivo(e))
    return JSONResponse({"detail": f"No se pudo usar la base de datos: {_motivo(e)}"}, status_code=503)


app.add_exception_handler(sqlite3.Error, error_de_base)
try:
    import psycopg
    app.add_exception_handler(psycopg.Error, error_de_base)
except ImportError:                 # solo hace falta con Postgres
    pass

def _probar_base_externa():
    url = os.getenv("DATABASE_URL")
    if not url:
        return {"configurada": False, "conecta": False, "detalle": "No hay DATABASE_URL."}
    servicio = next((s for s in ("supabase", "neon") if s in url), "otro")
    try:
        import psycopg
        with psycopg.connect(url, connect_timeout=15, prepare_threshold=None) as con:
            con.execute("SELECT 1")
    except Exception as e:
        return {"configurada": True, "servicio": servicio, "conecta": False, "detalle": _motivo(e)}
    return {"configurada": True, "servicio": servicio, "conecta": True, "detalle": ""}


@app.get("/api/base-externa", dependencies=[Depends(requiere_sesion)])
def base_externa():
    """¿Conecta DATABASE_URL? Sirve para comprobarla antes de usarla (como mucho un intento cada dos minutos)."""
    return nucleo.cache.obtener("base-externa", _probar_base_externa, ttl=120, version=0)


app.include_router(publico)
app.include_router(operacion.rutas, prefix="/api", dependencies=[Depends(requiere_sesion)])
app.include_router(informe.rutas, prefix="/api", dependencies=[Depends(requiere_sesion)])


@app.get("/_stcore/health")          # ruta de comprobación que ya tenía configurada el despliegue anterior
def salud_anterior():
    return PlainTextResponse("ok")


@app.api_route("/{ruta:path}", methods=["GET", "HEAD"])
def interfaz(ruta: str):
    """Archivos de la interfaz; cualquier otra ruta devuelve index.html (la navegación la resuelve React)."""
    if ruta.startswith("api/"):
        raise HTTPException(404, "Ruta no encontrada.")
    archivo = (DIST / ruta).resolve()
    if ruta and archivo.is_relative_to(DIST.resolve()) and archivo.is_file():
        largo = "public, max-age=31536000, immutable" if ruta.startswith("assets/") else "no-cache"
        return FileResponse(archivo, headers={"Cache-Control": largo})
    if not (DIST / "index.html").is_file():
        return PlainTextResponse("Falta compilar la interfaz: cd web && npm install && npm run build", status_code=503)
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
