import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, useApi } from '../api'
import { Boton, Contenido, Encabezado, Marca, Nota, Seccion, Tabla, useAccion, useAvisar } from '../ui'
import { CANALES, fechaHora } from '../formato'

const EJEMPLO = `telegram:
  token: "123456:ABC..."
twilio:
  account_sid: "AC..."
  auth_token: "..."
  desde: "+1..."`

export default function Canales() {
  const q = useApi('/canales', { cada: 15000 })
  const [paciente, setPaciente] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const verificar = () => ejecutar(async () => avisar(`Conectado como @${(await api('/canales/verificar', { metodo: 'POST' })).usuario}.`))
  return (
    <>
      <Encabezado titulo="Canales de contacto" descripcion="Conexión con los servicios de mensajería y pacientes autorizados" />
      <Contenido q={q}>{(d) => {
        const elegido = paciente || d.con_telegram[0]
        return (
          <>
            <div className="dos">
              <div className="caja pila">
                <div className="fila-acciones"><h2>Telegram</h2><Marca tono={d.telegram ? 'bajo' : 'neutro'}>{d.telegram ? 'Configurado' : 'Sin configurar'}</Marca></div>
                <p>Envía recordatorios con botones de respuesta y recibe las confirmaciones. Sin costo.</p>
                {d.telegram && <div><Boton ocupado={ocupado} onClick={verificar}>Verificar conexión</Boton></div>}
              </div>
              <div className="caja pila">
                <div className="fila-acciones"><h2>Twilio (SMS y llamadas)</h2><Marca tono={d.twilio ? 'bajo' : 'neutro'}>{d.twilio ? 'Configurado' : 'Sin configurar'}</Marca></div>
                <p>Envía SMS y llamadas con mensaje hablado. Con cuenta de prueba solo llega a números verificados en Twilio.</p>
              </div>
            </div>
            <Seccion titulo="Cómo configurar los canales">
              <details className="caja" open={!d.telegram && !d.twilio}>
                <summary>Ver instrucciones</summary>
                <ol className="pasos-texto">
                  <li>En Telegram, abra <b>@BotFather</b>, envíe <code>/newbot</code> y copie el token que entrega.</li>
                  <li>Defina la variable de entorno <code>TELEGRAM_BOT_TOKEN</code> o cree <code>config/canales.local.yaml</code> (no se sube al repositorio) con el contenido de abajo.</li>
                  <li>Twilio es opcional: cree una cuenta, verifique los números de prueba y copie Account SID, Auth Token y un número de origen.</li>
                  <li>Reinicie la aplicación.</li>
                </ol>
                <pre>{EJEMPLO}</pre>
              </details>
            </Seccion>
            <Seccion titulo="Pacientes autorizados" accion={<Link to="/admision">Registrar o vincular en Admisión</Link>}>
              <Tabla alta filas={d.destinatarios} clave={(f: any) => f.id_paciente + f.canal} vacio="Todavía no hay pacientes autorizados." columnas={[
                { titulo: 'N.° de historia', ver: (f: any) => f.id_paciente },
                { titulo: 'Canal', ver: (f: any) => CANALES[f.canal] ?? f.canal },
                { titulo: 'Destino (oculto)', ver: (f: any) => f.destino },
                { titulo: 'Fecha de alta', ver: (f: any) => fechaHora(f.alta) },
                { titulo: 'Estado', ver: (f: any) => (f.activo === 0 ? 'Dado de baja' : f.verificado === 1 ? 'Verificado' : 'Pendiente de verificación') },
              ]} />
            </Seccion>
            {d.telegram && d.con_telegram.length > 0 && (
              <Seccion titulo="Mensaje de prueba">
                <div className="caja fila-acciones">
                  <select style={{ maxWidth: 280 }} aria-label="Paciente" value={elegido} onChange={(e) => setPaciente(e.target.value)}>
                    {d.con_telegram.map((p: string) => <option key={p}>{p}</option>)}
                  </select>
                  <Boton tipo="principal" ocupado={ocupado} onClick={() => ejecutar(async () => { await api('/canales/prueba', { cuerpo: { id_paciente: elegido } }); avisar('Mensaje enviado.') })}>Enviar mensaje de prueba</Boton>
                </div>
                <Nota>Se envía por Telegram al paciente elegido.</Nota>
              </Seccion>
            )}
          </>
        )
      }}</Contenido>
    </>
  )
}
