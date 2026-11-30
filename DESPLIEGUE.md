# Despliegue gratuito: que la web abra desde un enlace y no se duerma

Tres servicios gratuitos, sin instalar nada en su PC (la interfaz React ya va compilada en `web/dist`):

| Servicio | Para qué | Costo |
|---|---|---|
| **Supabase** | Base de datos Postgres en la nube (los datos sobreviven a los reinicios) | Gratis |
| **Render** | Corre la web, el bot y el planificador en un solo proceso | Gratis |
| **UptimeRobot** | Hace ping cada 5 minutos para que Render no duerma el servicio y envía un correo si se cae | Gratis |

> Vercel no sirve para este proyecto: ejecuta funciones que viven segundos, y la web y el bot necesitan un servidor encendido.

Tiempo estimado: 15 minutos. Necesita una cuenta de GitHub (ya tiene el repositorio) y un correo.

## 1. Base de datos

**Para una demostración no hace falta ninguna.** Con `base_temporal: true` en `config/establecimiento.yaml` (así viene), la web
usa en Render una base propia, gratuita y sin cuotas, que se borra al reiniciar o volver a publicar. Si ya existe
`DATABASE_URL`, se ignora.

Para conservar los datos, ponga `base_temporal: false` y configure un Postgres. Por ejemplo, con Supabase:

1. Entre a https://supabase.com e inicie sesión con GitHub.
2. *New project*: nombre, una contraseña de base de datos **solo con letras y números** (guárdela) y la región más cercana a la
   del servicio en Render.
3. Pulse **Connect** y, en **Session pooler**, copie la dirección (`postgresql://postgres.xxxx:...@aws-...pooler.supabase.com:5432/postgres`).
   Reemplace `[YOUR-PASSWORD]` por la contraseña. No use *Direct connection*: solo admite IPv6 y Render no puede conectarse.

Las tablas las crea la aplicación sola y quedan con seguridad por fila activada. Sirve cualquier otro PostgreSQL.

## 2. Bot de Telegram
Use un token para la nube. **Un mismo token no puede ser atendido por dos servidores a la vez**: si probó el bot en su PC, deténgalo
(cierre `iniciar.py` o ábralo con `--sin-bot`) o cree otro bot con @BotFather (`/newbot`) para la nube. Si el token se expuso antes, revóquelo con `/revoke`.

## 3. Web y bot (Render)
1. Entre a https://render.com e inicie sesión con GitHub.
2. *New* → *Blueprint* → elija este repositorio. Render lee `render.yaml`.
3. Complete las variables secretas que pide:
   - `DATABASE_URL`: la dirección de Supabase (Session pooler).
   - `TELEGRAM_BOT_TOKEN`: el token del bot.
   - `APP_PASSWORD`: una contraseña para entrar a la web (obligatoria: la web maneja datos de pacientes).
   - `TWILIO_*`: opcionales (SMS y llamadas); déjelas vacías si no las usa.
4. *Apply*. La primera construcción tarda unos minutos. Al terminar tendrá un enlace como `https://gestion-inasistencias.onrender.com`.

## 4. Que no se duerma (UptimeRobot)
1. Entre a https://uptimerobot.com y cree una cuenta.
2. *Add new monitor* → tipo **HTTP(s)** → URL: `https://<su-app>.onrender.com/api/salud` → intervalo **5 minutos**.
3. En *Alert contacts*, deje su correo: recibirá un aviso si el servicio se cae.

## 5. Comprobar
Abra el enlace, ingrese la contraseña y verifique al pie del menú: **Avisos automáticos activos**, **Telegram conectado** y,
si configuró Twilio, **Llamadas desde la web disponibles** (puede tardar un minuto). Luego registre un paciente en
*Pacientes* y use **Llamar**.

## Qué tener en cuenta
- Los planes gratuitos pueden cambiar sus condiciones y no tienen garantía de disponibilidad. Con el ping cada 5 minutos el servicio se
  mantiene despierto; si se reinicia, el bot vuelve solo y los datos siguen en Supabase.
- El plan gratuito de Render tiene 512 MB de memoria. Por eso en la nube la explicación de cada caso usa un cálculo liviano
  (`NOSHOW_SIN_SHAP=1`) en lugar de SHAP.
- Twilio (cuenta de prueba) solo envía y llama a números verificados. En las llamadas antepone un aviso en inglés que pide
  pulsar una tecla; después se oye el mensaje en español, que Twilio pide a la propia web (`/api/voz/...`).
- El plan gratuito de Supabase pausa un proyecto tras una semana sin actividad y limita el tamaño (500 MB) y la transferencia.
- Con pacientes reales, los datos quedan en servicios de terceros: se requiere la autorización institucional y la aprobación de un
  comité de ética antes de usarlo fuera de una demostración.
