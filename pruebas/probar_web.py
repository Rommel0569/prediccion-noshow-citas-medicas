"""Prueba de la web (API): pacientes, citas, llamadas, respuestas, modo manual, lista de espera y acceso.

Usa servidores de prueba de Telegram y Twilio; no llama ni envía nada real.   Ejecutar:  python -m pruebas.probar_web
"""
import os
import pathlib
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
from noshow.config import cargar_config  # noqa: E402
from noshow.datos import cargar  # noqa: E402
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
post("/pacientes", **{**p, "id_paciente": "H1", "telefono": "930000020"})
antes = post("/evaluar", id_paciente="H1", fecha_cita=dia(10)).json()
for n in (-90, -60, -30):       # tres inasistencias ya registradas
    almacen.registrar_asistencia(almacen.agendar_cita("H1", HOY + timedelta(days=n), "Cardiología", "Mañana",
                                                      fecha_registro=HOY + timedelta(days=n - 7)), False)
r = post("/evaluar", id_paciente="H1", fecha_cita=dia(10))
verificar("evaluar a un paciente con historial usa sus inasistencias y sube el riesgo",
          r.status_code == 200 and r.json()["faltas_previas"] == 3 and r.json()["probabilidad"] > antes["probabilidad"])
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

# --- el modelo: distritos, predicciones guardadas, seguimiento y exportación
zonas = web.get("/api/catalogos").json()["zonas"]
verificar("el registro ofrece los 29 distritos de Arequipa", len(zonas) == 29 and "Cayma" in zonas)
id_pred = post("/citas", id_paciente="H1", fecha_cita=dia(5), servicio="Pediatría").json()["id_cita"]
verificar("al dar la cita se guarda lo que estimó el modelo", id_pred in almacen.citas_con_prediccion())
almacen.guardar_prediccion(id_pred, 0.99, "alto", "otro")
guardada = almacen.predicciones_y_resultado().set_index("id_cita").loc[id_pred]
verificar("la primera predicción no se reemplaza", guardada["modelo"] != "otro")
hoy_cita = post("/citas", id_paciente="H1", fecha_cita=dia(0), servicio="Neurología").json()["id_cita"]
post(f"/citas/{hoy_cita}/estado", estado="no_asistio")
s = web.get("/api/modelo/seguimiento").json()
verificar("el seguimiento compara predicción y asistencia real",
          s["cerradas"] >= 1 and s["inasistencias"] >= 1 and sum(n["citas"] for n in s["por_nivel"]) == s["cerradas"])
m = web.get("/api/modelo").json()
verificar("la pantalla El modelo entrega métricas y escenarios",
          m["comparacion"]["Gradient Boosting"]["auc"] > 0.7 and len(m["reduccion"]["escenarios"]) == 4 and m["piloto"]
          and all(g["diferencia"] > 0 for g in m["evidencia"]["grupos"]))
r = web.get("/api/modelo/historial.csv")
archivo = os.path.join(tempfile.mkdtemp(), "historial.csv")
pathlib.Path(archivo).write_bytes(r.content)
cfg_local = cargar_config("config/formato_estandar.yaml")
cfg_local["archivo_datos_abs"] = archivo
local, _ = cargar(cfg_local)
verificar("el historial exportado sirve para recalibrar",
          r.status_code == 200 and len(local) == s["historial"] and local["falto"].sum() >= 1 and "H1" in set(local["id_paciente"]))

# --- hora de la cita y mensaje enviado desde la web
r = post("/citas", id_paciente="H1", fecha_cita=dia(6), servicio="Dermatología", hora="15:30")
con_hora = almacen.obtener_cita(r.json()["id_cita"])
verificar("la cita guarda la hora exacta y deduce el turno", con_hora["hora"] == "15:30" and con_hora["turno"] == "Tarde")
verificar("una hora no válida se rechaza",
          post("/citas", id_paciente="H1", fecha_cita=dia(7), servicio="x", hora="25:00").status_code == 422)
ficha = web.get("/api/pacientes/H1").json()
verificar("la hora aparece en el mensaje y en la llamada",
          any("a las 15:30" in c["mensaje"] and "a las 15:30" in c["guion"] for c in ficha["citas"]))
almacen.registrar_destinatario("H1", "telegram", 4545)
antes = len(estado.enviados)
r = post(f"/citas/{con_hora['id_cita']}/mensaje", canal="telegram")
verificar("enviar mensaje desde la web usa Telegram con los botones",
          r.status_code == 200 and len(estado.enviados) == antes + 1 and "a las 15:30" in estado.enviados[-1]["text"]
          and "reply_markup" in estado.enviados[-1])
antes = len(estado.sms)
r = post(f"/citas/{con_hora['id_cita']}/mensaje", canal="sms")
verificar("también se puede enviar por SMS", r.status_code == 200 and len(estado.sms) == antes + 1)

# --- acceso con contraseña
os.environ["APP_PASSWORD"] = "clave-de-prueba"
anonimo = TestClient(app)
verificar("sin sesión no se ven datos ni se llama",
          anonimo.get("/api/hoy").status_code == 401 and anonimo.post("/api/llamadas", json={"id_paciente": "W1"}).status_code == 401)
verificar("la voz de las llamadas sigue disponible para Twilio", anonimo.post(urlsplit(url).path).status_code == 200)
verificar("con la contraseña se entra", anonimo.post("/api/sesion", json={"clave": "clave-de-prueba"}).status_code == 200
          and anonimo.get("/api/hoy").status_code == 200)

# --- web abierta sin contraseña (demostración)
os.environ["ACCESO_LIBRE"] = "1"
visitante = TestClient(app)
d = visitante.get("/api/pacientes/W0")
verificar("acceso libre: entra sin contraseña aunque esté definida",
          d.status_code == 200 and visitante.get("/api/sesion").json()["requiere"] is False
          and d.json()["telefono_autorizado"] == "+51930000010")

# --- fallo de la base de datos
os.environ["NOSHOW_DB"] = tempfile.mkdtemp()                  # una carpeta no se puede abrir como base
r = visitante.get("/api/contactos/csv")
verificar("si la base falla, la web dice la causa sin datos de conexión",
          r.status_code == 503 and "base de datos" in r.json()["detail"])

servidor.shutdown()
print(f"\n{sum(resultados)}/{len(resultados)} verificaciones correctas")
raise SystemExit(0 if all(resultados) else 1)
