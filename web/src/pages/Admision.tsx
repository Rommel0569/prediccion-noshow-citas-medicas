import { useState, type FormEvent } from 'react'
import { api, invalidar, useApi } from '../api'
import { Aviso, Boton, Campo, Casilla, Contenido, Encabezado, Marca, Nota, Seccion, Tabla, useAccion, useAvisar } from '../ui'
import { fechaHora, num } from '../formato'

type Vinculo = { id_paciente: string; enlace: string; qr: string }
const VACIO = { id_paciente: '', edad: 35, zona: '', telefono: '', subsidio: false, hipertension: false, diabetes: false, consentimiento: false }

export default function Admision() {
  const catalogos = useApi('/catalogos')
  const q = useApi('/pacientes', { cada: 5000 })      // el estado cambia en cuanto el paciente verifica en Telegram
  const [f, setF] = useState(VACIO)
  const [vinculo, setVinculo] = useState<Vinculo | null>(null)
  const [elegido, setElegido] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const poner = (cambio: Partial<typeof VACIO>) => setF((a) => ({ ...a, ...cambio }))

  const registrar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      const r = await api('/pacientes', { cuerpo: f })
      setVinculo(r.vinculo)
      avisar(`Paciente ${r.id_paciente} registrado.`)
      if (r.aviso) avisar(r.aviso, true)
      setF(VACIO)
      invalidar()
    })
  }
  const nuevoEnlace = (id: string) => ejecutar(async () => setVinculo(await api(`/pacientes/${encodeURIComponent(id)}/enlace`, { metodo: 'POST' })))
  const copiar = (texto: string) => navigator.clipboard.writeText(texto)
    .then(() => avisar('Enlace copiado.'), () => avisar('No se pudo copiar; selecciónelo manualmente.', true))

  return (
    <>
      <Encabezado titulo="Admisión de pacientes" descripcion="Registro del paciente y vinculación de su Telegram para recibir avisos" />
      <ol className="pasos">
        <li>Registro<span>Admisión toma los datos del paciente y su teléfono, con su consentimiento.</span></li>
        <li>QR o enlace<span>El sistema genera un código de un solo uso asociado a ese registro.</span></li>
        <li>Verificación automática<span>El paciente lo abre en Telegram y comparte su número; el bot lo compara con el registrado.</span></li>
      </ol>
      {q.datos && !q.datos.telegram && <Aviso tono="alerta">Telegram no está configurado: se puede registrar al paciente, pero no generar el enlace de vinculación.</Aviso>}
      {q.datos?.telegram && !q.datos.bot_activo && <Aviso>El bot no está atendiendo en este momento; el enlace funcionará cuando esté activo.</Aviso>}

      <Seccion titulo="Registrar paciente">
        <form className="caja pila" onSubmit={registrar}>
          <div className="rejilla">
            <Campo rotulo="N.° de historia clínica (anonimizado)"><input required maxLength={40} value={f.id_paciente} onChange={(e) => poner({ id_paciente: e.target.value })} /></Campo>
            <Campo rotulo="Edad"><input type="number" min={0} max={110} required value={f.edad} onChange={(e) => poner({ edad: Number(e.target.value) })} /></Campo>
            <Campo rotulo="Distrito de residencia">
              <select value={f.zona} onChange={(e) => poner({ zona: e.target.value })}>
                <option value="">(otro)</option>
                {catalogos.datos?.zonas.map((z: string) => <option key={z}>{z}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Teléfono celular" ayuda="Para SMS, llamadas y verificar la identidad en Telegram.">
              <input type="tel" required placeholder="930 000 000" value={f.telefono} onChange={(e) => poner({ telefono: e.target.value })} />
            </Campo>
          </div>
          <div className="fila-acciones">
            <Casilla valor={f.subsidio} cambiar={(subsidio) => poner({ subsidio })}>Seguro subsidiado (SIS)</Casilla>
            <Casilla valor={f.hipertension} cambiar={(hipertension) => poner({ hipertension })}>Hipertensión</Casilla>
            <Casilla valor={f.diabetes} cambiar={(diabetes) => poner({ diabetes })}>Diabetes</Casilla>
          </div>
          <Casilla valor={f.consentimiento} cambiar={(consentimiento) => poner({ consentimiento })}>El paciente autoriza recibir avisos de sus citas por Telegram, SMS y llamadas</Casilla>
          <div><Boton type="submit" tipo="principal" ocupado={ocupado} disabled={!f.consentimiento}>Registrar y generar QR</Boton></div>
        </form>
      </Seccion>

      {vinculo && (
        <Seccion titulo="Vinculación del paciente">
          <div className="caja qr">
            <img src={vinculo.qr} alt={`Código QR de vinculación del paciente ${vinculo.id_paciente}`} />
            <div>
              <h3>Paciente {vinculo.id_paciente}</h3>
              <p>Muestre el QR en pantalla o entregue el enlace. Es de un solo uso y vence en 7 días. Al abrirlo, el bot pedirá al paciente compartir su número.</p>
              <code className="enlace">{vinculo.enlace}</code>
              <Boton onClick={() => copiar(vinculo.enlace)}>Copiar enlace</Boton>
            </div>
          </div>
        </Seccion>
      )}

      <Seccion titulo="Pacientes registrados" accion={q.datos?.telegram && q.datos.pacientes.length > 0 && (
        <div className="fila-acciones">
          <select aria-label="Paciente para un nuevo enlace" value={elegido} onChange={(e) => setElegido(e.target.value)}>
            <option value="">Elegir paciente…</option>
            {q.datos.pacientes.map((p: any) => <option key={p.id_paciente}>{p.id_paciente}</option>)}
          </select>
          <Boton disabled={!elegido} ocupado={ocupado} onClick={() => nuevoEnlace(elegido)}>Generar enlace y QR</Boton>
        </div>
      )}>
        <Contenido q={q}>{(d) => (
          <>
            <Tabla alta filas={d.pacientes} clave={(p: any) => p.id_paciente} vacio="Todavía no hay pacientes registrados." columnas={[
              { titulo: 'N.° de historia', ver: (p: any) => p.id_paciente },
              { titulo: 'Edad', ver: (p: any) => p.edad, num: true },
              { titulo: 'Distrito', ver: (p: any) => p.zona || '—' },
              { titulo: 'Teléfono', ver: (p: any) => p.telefono || '—' },
              { titulo: 'Vinculación a Telegram', ver: (p: any) => <Marca tono={p.vinculacion === 'Verificado' ? 'bajo' : p.vinculacion === 'Sin vincular' ? 'neutro' : 'medio'}>{p.vinculacion}</Marca> },
              { titulo: 'Registrado', ver: (p: any) => fechaHora(p.creado) },
            ]} />
            {d.pacientes.length > 0 && <Nota>{num(d.pacientes.filter((p: any) => p.vinculacion === 'Verificado').length)} de {num(d.pacientes.length)} pacientes con Telegram verificado. El estado se actualiza solo.</Nota>}
          </>
        )}</Contenido>
      </Seccion>
    </>
  )
}
