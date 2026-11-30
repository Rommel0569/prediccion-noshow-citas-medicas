"""Prueba de la web (API): pacientes, citas, llamadas, respuestas, modo manual, lista de espera y acceso.

Usa servidores de prueba de Telegram y Twilio; no llama ni envía nada real.   Ejecutar:  python -m pruebas.probar_web
"""
import os
import tempfile
from datetime import date, timedelta
from urllib.parse import urlsplit

from pruebas import mocks

estado, _canales, servidor = mocks.iniciar()
BASE = f"http://127.0.0.1:{servidor.server_port}"
# estas variables mandan sobre config/canales.local.yaml: nada sale a los servicios reales
os.environ.update(NOSHOW_DB=os.path.join(tempfile.mkdtemp(), "web.db"), TELEGRAM_BOT_TOKEN="TOKEN", TELEGRAM_API_BASE=BASE,
                  TWILIO_ACCOUNT_SID="AC1", TWILIO_AUTH_TOKEN="tok", TWILIO_FROM="+15005550006", TWILIO_API_BASE=BASE,
                  URL_PUBLICA="https://web.ejemplo", APP_PASSWORD="", ACCESO_LIBRE="0", TWILIO_URL_LLAMADA="", TWILIO_PLANTILLA_SMS="")
os.environ.pop("DATABASE_URL", None)

from fastapi.testclient import TestClient                      # noqa: E402

from api.main import app                                       # noqa: E402
from noshow.contacto import almacen, trabajador                # noqa: E402

web = TestClient(app)
resultados = []
HOY = date.today()


def verificar(nombre, condicion):
    resultados.append(bool(condicion))
    print(("OK    " if condicion else "FALLA ") + nombre)


def post(ruta, **cuerpo):
    return web.post("/api" + ruta, json=cuerpo)


def dia(n):
    return str(HOY + timedelta(days=n))


def hoy():
    return web.get("/api/hoy").json()


# --- pacientes
p = {"id_paciente": "W1", "edad": 40, "telefono": "930 000 001", "consentimiento": True}
r = post("/pacientes", **p)
verificar("registrar un paciente devuelve el QR de Telegram", r.status_code == 200 and r.json()["vinculo"]["qr"])
verificar("sin consentimiento no se registra", post("/pacientes", **{**p, "id_paciente": "X", "consentimiento": False}).status_code == 422)
verificar("un número ya registrado no se sobrescribe sin querer", post("/pacientes", **p).status_code == 409)
verificar("editar actualiza el teléfono",
          post("/pacientes", **{**p, "telefono": "930000009", "actualizar": True}).status_code == 200
          and web.get("/api/pacientes/W1").json()["telefono_autorizado"] == "+51930000009")

# --- citas
ev = post("/evaluar", id_paciente="W1", fecha_cita=dia(10)).json()
verificar("la evaluación usa los datos del paciente", 0 < ev["probabilidad"] < 1 and ev["accion"] and ev["factores"])
r = post("/citas", id_paciente="W1", fecha_cita=dia(2), servicio="Cardiología")
cita = r.json()["id_cita"]
verificar("agendar una cita", r.status_code == 200)
verificar("no se duplica la misma cita", post("/citas", id_paciente="W1", fecha_cita=dia(2), servicio="Cardiología").status_code == 409)
verificar("no se agenda en el pasado", post("/citas", id_paciente="W1", fecha_cita=dia(-1), servicio="x").status_code == 422)

# --- llamada desde la web
r = post("/llamadas", id_paciente="W1", id_cita=cita)
verificar("el botón Llamar inicia la llamada", r.status_code == 200 and len(estado.llamadas) == 1)
llamada = r.json()
url = estado.llamadas[-1].get("Url", "")
verificar("Twilio recibe una dirección de esta web (sirve con cuenta de prueba)",
          url.startswith("https://web.ejemplo/api/voz/") and "Twiml" not in estado.llamadas[-1])
verificar("llama al teléfono autorizado", estado.llamadas[-1]["To"] == "+51930000009")
voz = web.post(urlsplit(url).path)
verificar("la dirección entrega el mensaje en español",
          voz.status_code == 200 and "xml" in voz.headers["content-type"] and "Cardiología" in voz.text and "es-MX" in voz.text)
verificar("una dirección alterada se rechaza", web.get(urlsplit(url).path[:-3] + "abc").status_code == 404)
e = web.get(f"/api/llamadas/{llamada['id_contacto']}").json()
verificar("la web muestra el estado de la llamada", e["texto"] == "Finalizada" and e["final"] and e["segundos"] == 12)
verificar("no se llama dos veces seguidas", post("/llamadas", id_paciente="W1", id_cita=cita).status_code == 429)
r = post("/llamadas/resultado", id_paciente="W1", id_cita=cita, id_llamada=llamada["id_contacto"], respuesta="confirmo")
verificar("anotar 'confirmó' confirma la cita", r.status_code == 200 and almacen.obtener_cita(cita)["estado"] == "confirmada")
verificar("paciente sin registrar: no se llama", post("/llamadas", id_paciente="NADIE").status_code == 404)

# --- llamada a un paciente sin cita
r = post("/llamadas/resultado", id_paciente="W3X", respuesta="atendido")
verificar("no se anota nada a un paciente inexistente", r.status_code == 404)
post("/pacientes", **{**p, "id_paciente": "W0", "telefono": "930000010"})
libre = post("/llamadas", id_paciente="W0").json()
verificar("sin cita se puede llamar y anotar que contestó",
          post("/llamadas/resultado", id_paciente="W0", id_llamada=libre["id_contacto"], respuesta="atendido").status_code == 200)
verificar("sin cita no se puede confirmar", post("/llamadas/resultado", id_paciente="W0", respuesta="confirmo").status_code == 422)

# --- errores de Twilio
post("/pacientes", **{**p, "id_paciente": "W2", "telefono": "930000002"})
estado.rechazo = "The number +51930000002 is unverified. Trial accounts may only make calls to verified numbers."
r = post("/llamadas", id_paciente="W2")
verificar("número no verificado: mensaje claro", r.status_code == 502 and "verificados" in r.json()["detail"])
estado.rechazo = None
estado.cuenta_prueba = True
os.environ["URL_PUBLICA"] = ""
r = post("/llamadas", id_paciente="W2")
verificar("sin dirección pública, la cuenta de prueba sugiere marcar a mano",
          r.status_code == 502 and "marque" in r.json()["detail"].lower())
estado.cuenta_prueba = False
os.environ["URL_PUBLICA"] = "https://web.ejemplo"

# --- modo manual: no envía nada y deja la gestión con su guion
cita2 = post("/citas", id_paciente="W2", fecha_cita=dia(1), servicio="Pediatría").json()["id_cita"]
web.put("/api/modo", json={"manual": True})
antes = (len(estado.enviados), len(estado.sms), len(estado.llamadas))
post("/contactar")
h = hoy()
pend = [x for x in h["pendientes"] if x["id_cita"] == cita2]
verificar("en modo manual no se envía nada", (len(estado.enviados), len(estado.sms), len(estado.llamadas)) == antes)
verificar("la gestión queda en 'Por atender' con teléfono y guion",
          len(pend) == 1 and pend[0]["telefono"] == "+51930000002" and "Pediatría" in pend[0]["mensaje"])
post("/llamadas/resultado", id_paciente="W2", id_cita=cita2, id_pendiente=pend[0]["id"], respuesta="sin_respuesta")
pend2 = [x for x in hoy()["pendientes"] if x["id_cita"] == cita2]
verificar("'no contestó' la deja pendiente y cuenta el intento", len(pend2) == 1 and pend2[0]["intentos"] == 1)
post("/llamadas/resultado", id_paciente="W2", id_cita=cita2, id_pendiente=pend2[0]["id"], respuesta="reprogramo")
h = hoy()
verificar("'pide reprogramar' pasa a la lista de reprogramación",
          any(x["id_cita"] == cita2 for x in h["reprogramar"]) and not any(x["id_cita"] == cita2 for x in h["pendientes"]))
r = post("/citas", id_paciente="W2", fecha_cita=dia(8), servicio="Pediatría", reemplaza=cita2)
verificar("reprogramar crea la nueva y libera la anterior", r.status_code == 200 and almacen.obtener_cita(cita2)["estado"] == "cancelada")
verificar("el resultado no se puede anotar a nombre de otro paciente",
          post("/llamadas/resultado", id_paciente="W1", id_llamada=pend2[0]["id"], respuesta="confirmo").status_code == 422)
web.put("/api/modo", json={"manual": False})
verificar("volver a automático", not trabajador.modo_manual())

# --- lista de espera y cupos
verificar("solo entran a la lista pacientes registrados", post("/cupos/espera", id_paciente="NADIE").status_code == 404)
post("/pacientes", **{**p, "id_paciente": "W3", "telefono": "930000003"})
ide = post("/cupos/espera", id_paciente="W3", servicio="Pediatría").json()["id_espera"]
verificar("no se repite en la lista", post("/cupos/espera", id_paciente="W3", servicio="Pediatría").status_code == 409)
libres = web.get("/api/cupos").json()["libres"]
verificar("el cupo cancelado aparece como libre", any(x["id_cita"] == cita2 for x in libres))
r = post("/cupos/reasignar").json()["resultado"]
verificar("se ofrece a la lista de espera", any(x.get("id_espera") == ide for x in r))
verificar("retirar de la lista", post(f"/cupos/espera/{ide}/retirar").status_code == 200
          and ide not in [x["id_espera"] for x in web.get("/api/cupos").json()["espera"]])

# --- estados de cita
verificar("la asistencia no se registra antes del día", post(f"/citas/{cita}/estado", estado="atendida").status_code == 409)
verificar("cancelar una cita", post(f"/citas/{cita}/estado", estado="cancelada").status_code == 200
          and almacen.obtener_cita(cita)["estado"] == "cancelada")
verificar("una cita cancelada ya no se confirma", post(f"/citas/{cita}/estado", estado="confirmada").status_code == 409)

# --- acceso con contraseña
os.environ["APP_PASSWORD"] = "clave-de-prueba"
anonimo = TestClient(app)
verificar("sin sesión no se ven datos ni se llama",
          anonimo.get("/api/hoy").status_code == 401 and anonimo.post("/api/llamadas", json={"id_paciente": "W1"}).status_code == 401)
verificar("la voz de las llamadas sigue disponible para Twilio", anonimo.post(urlsplit(url).path).status_code == 200)
verificar("con la contraseña se entra", anonimo.post("/api/sesion", json={"clave": "clave-de-prueba"}).status_code == 200
          and anonimo.get("/api/hoy").status_code == 200)

# --- web abierta sin contraseña
os.environ["ACCESO_LIBRE"] = "1"
visitante = TestClient(app)
d = visitante.get("/api/pacientes/W0")
verificar("acceso libre: entra sin contraseña aunque esté definida",
          d.status_code == 200 and visitante.get("/api/sesion").json()["requiere"] is False)
verificar("acceso libre en internet: el teléfono no se muestra completo",
          "930000010" not in d.text and d.json()["telefono_autorizado"].endswith("010") and d.json()["oculto"]
          and all("+519" not in p["telefono"] for p in visitante.get("/api/hoy").json()["pendientes"]))
import api.operacion as operacion                              # noqa: E402
operacion._llamadas_recientes.extend([__import__("time").time()] * operacion.TOPE_LLAMADAS_ABIERTA)
post("/pacientes", **{**p, "id_paciente": "W9", "telefono": "930000019"})
verificar("acceso libre: hay un máximo de llamadas por hora", post("/llamadas", id_paciente="W9").status_code == 429)

servidor.shutdown()
print(f"\n{sum(resultados)}/{len(resultados)} verificaciones correctas")
raise SystemExit(0 if all(resultados) else 1)
