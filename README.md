# Gestión autónoma de inasistencias a citas médicas

Proyecto del curso Gestión de Sistemas y Tecnologías de Información (UNSA). El sistema estima la probabilidad de que un
paciente falte a su cita, decide cómo contactarlo (Telegram, SMS, llamada o visita), registra su respuesta y ofrece los
cupos que quedan libres a la lista de espera.

El modelo base se entrenó con el único dataset público latinoamericano con datos a nivel de cita (Kaggle *Medical
Appointment No Shows*, Brasil, 110 527 citas) y usa solo variables que existen en cualquier sistema de citas de la región.

## 1. Ejecutar

Requiere Python 3.10 o superior. La interfaz ya viene compilada.

```bash
pip install -r requirements.txt
python iniciar.py
```

Abre http://localhost:8501. Si hay token de Telegram, también enciende el bot y el planificador; con `--sin-bot` abre solo
la web (úselo si el despliegue en la nube ya está atendiendo ese bot).

## 2. La web

Está pensada para el personal de admisión y citas: una pantalla por tarea.

| Pantalla | Para qué |
|---|---|
| **Hoy** | Pacientes por atender (con botón **Llamar**), quienes piden reprogramar, citas de los próximos 7 días y cupos libres. Permite elegir contactos automáticos o hechos por el personal |
| **Pacientes** | Registrar y editar, con consentimiento; QR de Telegram; llamar o dar cita |
| **Nueva cita** | Riesgo de que el paciente falte, qué conviene hacer y por qué, antes de agendar |
| **Citas** | Confirmar, reprogramar, cancelar y registrar la asistencia |
| **Lista de espera** | Cupos libres, pacientes que esperan y ofertas hechas |
| **Contactos realizados** | Mensajes y llamadas, respuestas y fallos; descarga en CSV |
| **El modelo** | Desempeño en datos de prueba, reducción esperada, predicción frente a asistencia real y descarga del historial |

### Llamadas

El botón **Llamar** aparece en cada paciente. La ventana permite:

- **Llamar desde la web** (Twilio): muestra el estado de la llamada. El paciente escucha el mensaje en español.
- **Marcar desde mi teléfono**: abre el marcador con el número, con el guion a la vista.
- **Anotar la respuesta**: confirmó, canceló, pide reprogramar o no contestó (queda pendiente para reintentar).

Para que la llamada diga el mensaje propio, Twilio debe poder pedirlo a la web: en Render funciona solo
(`RENDER_EXTERNAL_URL`); en otro servidor defina `URL_PUBLICA`. En un equipo sin dirección pública hace falta una cuenta de
pago. La cuenta de prueba solo llama a números verificados y antepone un aviso en inglés que pide pulsar una tecla.

## 3. Contacto automático y bot

El planificador revisa las citas cada 5 minutos y contacta por el canal verificado de cada paciente dentro de su ventana de
tiempo (72 h para confirmar, 48 h para recordar): Telegram; si solo hay teléfono, SMS o llamada; si no hay canal, queda para
el personal. Si a 48 h de la cita no hay respuesta, escala a llamada (esperando al menos 12 h desde el mensaje), y el día
anterior repite el recordatorio. Se ofrecen a la lista de espera los cupos cancelados y, en las últimas 24 h, los de citas
prioritarias que no confirmaron pese a haber sido contactadas con al menos 12 h para responder.
En modo **"Los hago yo"** no envía nada: prepara la lista de pacientes por atender.

El bot de Telegram entiende español coloquial y actúa solo sobre las citas del paciente (consultar, confirmar, cancelar,
reprogramar, hablar con una persona, baja) y ante urgencias deriva al 106. Los datos que responde están en
`config/establecimiento.yaml`.

### Credenciales (nunca se suben al repositorio)

1. **Telegram (gratis):** cree un bot con @BotFather (`/newbot`) y copie el token.
2. Copie `config/canales.ejemplo.yaml` como `config/canales.local.yaml` y complételo, o use variables de entorno
   (`TELEGRAM_BOT_TOKEN`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`).
3. Acceso: `acceso_libre: true` en `config/establecimiento.yaml` abre la web sin contraseña, solo para demostraciones. Con
   pacientes reales póngalo en `false` y defina `APP_PASSWORD`.

Despliegue gratuito (Render y UptimeRobot; la base externa es opcional): [DESPLIEGUE.md](DESPLIEGUE.md).

## 4. Estructura

```
api/            API web (FastAPI): acceso, rutas, caché y servicios en segundo plano
web/src/        interfaz en React
web/dist/       interfaz compilada que sirve la API (regenerar: cd web && npm install && npm run build)
noshow/         modelo, variables, reglas de decisión e indicadores
noshow/contacto/  base de datos, canales, bot, planificador, llamadas y lista de espera
herramientas/   entrenar, evaluar, resultados_ml, recalibrar y experimentos
pruebas/        pruebas automáticas
config/         parámetros por establecimiento
datos/          plantillas, ejemplos y resultados de las pruebas
modelos/        modelo entrenado y reportes de evaluación
iniciar.py      arranque local          iniciar_nube.py  arranque en la nube
```

## 5. Pruebas

Sin red ni credenciales (usan servidores de prueba de Telegram y Twilio):

```bash
python -m pruebas.probar_casos          # 11: reglas sobre 100 casos de Arequipa
python -m pruebas.probar_contacto       # 31: vinculación, envíos, respuestas y cupos
python -m pruebas.probar_conversacion   # 26: bot
python -m pruebas.probar_autonomia      # 28: planificador y orden del flujo de contacto
python -m pruebas.probar_web            # 54: pantallas (API), mensajes, hora, llamadas, modo manual y acceso
```

## 6. Aplicarlo en otro establecimiento

### 6.1 Datos

Una fila por cita, anonimizada (plantilla en `datos/plantilla_citas.csv`):

| Columna | ¿Obligatoria? | Fuente típica en Perú |
|---|---|---|
| id_paciente | Sí | N.° de historia clínica o DNI, **anonimizado** |
| fecha_registro | Sí | Fecha en que se otorgó la cita (EsSI / SIHCE) |
| fecha_cita | Sí | Fecha de la consulta |
| edad | Sí | Años |
| zona | Sí | Distrito de residencia |
| falto | Para entrenar o recalibrar | Estado de la cita |
| subsidio | Recomendada | SIS = 1 |
| hipertension, diabetes | Opcional | CIE-10 (I10–I15, E10–E14) |
| canal_disponible | Recomendada | whatsapp / sms_voz / ninguno |
| servicio, turno | Recomendada | Entran al modelo al reentrenar |

### 6.2 Configuración

Copie `config/plantilla_otro_lugar.yaml` como `config/mi_hospital.yaml` y complete las columnas, los textos que indican
inasistencia (`valores.falto_si`), la capacidad de llamadas (`niveles.alto_percentil`) y los costos.

| Datos disponibles | Qué hacer | Comando |
|---|---|---|
| Sin datos locales | Usar el modelo base (ordena bien el riesgo; los % son aproximados) | — |
| Unos cientos de citas con resultado (mínimo 200) | Recalibrar | `python -m herramientas.recalibrar --config config/mi_hospital.yaml --salida modelos/mi_hospital.joblib` |
| Varios miles de citas (idealmente un año) | Reentrenar | `python -m herramientas.entrenar --config config/mi_hospital.yaml --salida modelos/mi_hospital.joblib` |

La pantalla **El modelo** descarga el historial registrado en la web en este mismo formato. En la curva de aprendizaje,
con 1 000 citas el AUC medio fue 0,671; con 5 000, 0,705; y con 20 000, 0,728.

Para que la web use otro modelo, cambie `MODELO` en `api/nucleo.py` y la configuración en `noshow/parametros.py`.

## 7. Resultados del modelo base y limitaciones

- 110 516 citas válidas, 20,19 % de inasistencia. Partición temporal 80/20.
- Gradient Boosting: AUC 0,731 (IC95 % 0,724–0,738), PR-AUC 0,344. Al marcar el 20 % de las citas agendadas encuentra el
  28,2 % de las inasistencias (azar: 20 %; regla de solo anticipación: 23,2 %).
- Simulación sobre inasistencias reales (`herramientas/evaluar.py`): el sistema evita 1 038 de 4 882 (−21 %) frente a 634
  (−13 %) del SMS a todos, a S/ 14,24 por inasistencia evitada.
- El SMS se asocia a −16 % de inasistencia al comparar citas con la misma anticipación (dato observacional).
- Validación en 5 periodos sucesivos: AUC medio 0,737. En zonas ocultadas al entrenar: 0,728 frente a 0,731.
- Reducción esperada según supuestos: 5,1 % (conservador), 10,4 % (prudente), 21,3 % (referencia) y 25,2 % (optimista).
- Con las mismas variables, LightGBM, XGBoost y CatBoost dan AUC de 0,730 a 0,732 (`herramientas/comparar_boosting.py`).
- Observado en los datos (citas con 3 o más días): con SMS faltó el 26,2 % y sin SMS el 32,7 % (ajustado). La diferencia es
  mayor en el tercio de más riesgo (7,6 puntos) que en el de menos (4,9). Es observacional: la prueba de falsificación
  muestra que quienes recibieron SMS tenían más inasistencias previas.
- Todo lo anterior se recalcula con `python -m herramientas.resultados_ml --figuras figuras` (las figuras requieren matplotlib).
- La anticipación es el factor dominante: sin las citas del mismo día el AUC baja a 0,60.
- El modelo no se validó con datos peruanos; el efecto de la llamada y la visita proviene de la literatura; los costos de
  visita y consulta son supuestos. Falta un piloto en un establecimiento.

## 8. Privacidad, datos y licencia

Solo datos anonimizados: no se deben subir nombres, DNI ni teléfonos. El teléfono se usa únicamente para el contacto
autorizado y no entra al modelo. Con pacientes reales se requiere autorización institucional y aprobación ética.

El dataset original (J. Hoppen, Kaggle, CC BY-NC-SA 4.0, uso no comercial) **no se incluye**: descárguelo de
https://www.kaggle.com/datasets/joniarroba/noshowappointments como `datos/KaggleV2-May-2016.csv` solo para reentrenar
(`python -m herramientas.entrenar --config config/kaggle_brasil.yaml`). Los archivos derivados incluidos
(`modelos/sistema_historial.csv.gz`, `datos/agenda_demo.csv`, etc.) se comparten bajo la misma licencia. Uso académico.
