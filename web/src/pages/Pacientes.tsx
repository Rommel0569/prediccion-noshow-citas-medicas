import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, invalidar, useApi } from '../api'
import { Aviso, Boton, Campo, Casilla, Contenido, Dialogo, Encabezado, Marca, Tabla, useAccion, useAvisar } from '../ui'
import { BotonLlamar } from '../Llamada'
import { fecha, num } from '../formato'

type Vinculo = { id_paciente: string; enlace: string; qr: string }
const VACIO = { id_paciente: '', edad: '' as number | '', zona: '', telefono: '', subsidio: false, hipertension: false, diabetes: false, consentimiento: false }

function Formulario({ inicial, editando, cerrar, registrado }: {
  inicial: typeof VACIO; editando: boolean; cerrar: () => void; registrado: (id: string, vinculo: Vinculo | null) => void
}) {
  const catalogos = useApi('/catalogos')
  const [f, setF] = useState(inicial)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const poner = (cambio: Partial<typeof VACIO>) => setF((a) => ({ ...a, ...cambio }))
  const guardar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      const r = await api('/pacientes', { cuerpo: { ...f, actualizar: editando } })
      avisar(r.actualizado ? 'Datos actualizados.' : `Paciente ${r.id_paciente} registrado.`)
      if (r.aviso) avisar(r.aviso, true)
      invalidar()
      registrado(r.id_paciente, r.vinculo)
    })
  }
  return (
    <Dialogo titulo={editando ? `Editar paciente ${inicial.id_paciente}` : 'Registrar paciente'} cerrar={cerrar}>
      <form className="pila" onSubmit={guardar}>
        <div className="rejilla">
          <Campo rotulo="N.° de historia clínica" ayuda="Sin nombres ni DNI.">
            <input required autoFocus={!editando} readOnly={editando} maxLength={40} value={f.id_paciente} onChange={(e) => poner({ id_paciente: e.target.value })} />
          </Campo>
          <Campo rotulo="Teléfono celular">
            <input type="tel" required placeholder="930 000 000" value={f.telefono} onChange={(e) => poner({ telefono: e.target.value })} />
          </Campo>
          <Campo rotulo="Edad">
            <input type="number" min={0} max={110} required value={f.edad} onChange={(e) => poner({ edad: e.target.value === '' ? '' : Number(e.target.value) })} />
          </Campo>
          <Campo rotulo="Distrito de residencia">
            <select value={f.zona} onChange={(e) => poner({ zona: e.target.value })}>
              <option value="">Otro o no lo sabe</option>
              {catalogos.datos?.zonas.map((z: string) => <option key={z}>{z}</option>)}
            </select>
          </Campo>
        </div>
        <div className="fila-acciones">
          <Casilla valor={f.subsidio} cambiar={(subsidio) => poner({ subsidio })}>Tiene SIS</Casilla>
          <Casilla valor={f.hipertension} cambiar={(hipertension) => poner({ hipertension })}>Hipertensión</Casilla>
          <Casilla valor={f.diabetes} cambiar={(diabetes) => poner({ diabetes })}>Diabetes</Casilla>
        </div>
        <Casilla valor={f.consentimiento} cambiar={(consentimiento) => poner({ consentimiento })}>El paciente autoriza recibir avisos de sus citas por Telegram, SMS y llamadas</Casilla>
        <div className="dialogo-pie">
          <Boton onClick={cerrar}>Volver</Boton>
          <Boton type="submit" tipo="principal" ocupado={ocupado} disabled={!f.consentimiento}>{editando ? 'Guardar cambios' : 'Registrar paciente'}</Boton>
        </div>
      </form>
    </Dialogo>
  )
}

function Vinculacion({ id, vinculo, cerrar }: { id: string; vinculo: Vinculo | null; cerrar: () => void }) {
  const navegar = useNavigate()
  const avisar = useAvisar()
  const copiar = (texto: string) => navigator.clipboard.writeText(texto)
    .then(() => avisar('Enlace copiado.'), () => avisar('No se pudo copiar; selecciónelo manualmente.', true))
  return (
    <Dialogo titulo={`Paciente ${id}`} cerrar={cerrar}>
      {vinculo ? (
        <div className="qr">
          <img src={vinculo.qr} alt={`Código QR de Telegram del paciente ${id}`} />
          <div>
            <p>Pida al paciente que escanee el código, pulse <b>Iniciar</b> en Telegram y comparta su número. El código sirve una vez y vence en 7 días.</p>
            <code className="enlace">{vinculo.enlace}</code>
            <Boton chico onClick={() => copiar(vinculo.enlace)}>Copiar enlace</Boton>
          </div>
        </div>
      ) : <Aviso>Los avisos llegarán a su teléfono por llamada o SMS.</Aviso>}
      <div className="dialogo-pie">
        <Boton onClick={cerrar}>Cerrar</Boton>
        <BotonLlamar destino={{ id_paciente: id }} />
        <Boton tipo="principal" onClick={() => navegar(`/nueva-cita?paciente=${encodeURIComponent(id)}`)}>Dar una cita</Boton>
      </div>
    </Dialogo>
  )
}

export default function Pacientes() {
  const q = useApi('/pacientes', { cada: 5000 })      // el estado de Telegram cambia en cuanto el paciente verifica
  const [buscar, setBuscar] = useState('')
  const [formulario, setFormulario] = useState<{ inicial: typeof VACIO; editando: boolean } | null>(null)
  const [vinculacion, setVinculacion] = useState<{ id: string; vinculo: Vinculo | null } | null>(null)
  const [ocupado, ejecutar] = useAccion()
  const navegar = useNavigate()

  const editar = (id: string) => ejecutar(async () => {
    const { paciente: p, oculto } = await api(`/pacientes/${encodeURIComponent(id)}`)
    setFormulario({ editando: true, inicial: { ...p, subsidio: !!p.subsidio, hipertension: !!p.hipertension, diabetes: !!p.diabetes, consentimiento: false, telefono: oculto ? '' : p.telefono } })
  })
  const telegram = (id: string) => ejecutar(async () => {
    const vinculo = await api(`/pacientes/${encodeURIComponent(id)}/enlace`, { metodo: 'POST' })
    setVinculacion({ id, vinculo })
  })

  return (
    <>
      <Encabezado titulo="Pacientes" descripcion="Registre al paciente con su teléfono y consentimiento; desde aquí puede llamarlo o darle una cita">
        <Boton tipo="principal" onClick={() => setFormulario({ inicial: VACIO, editando: false })}>Registrar paciente</Boton>
      </Encabezado>
      <Contenido q={q}>{(d) => {
        const t = buscar.trim().toLowerCase()
        const filas = t ? d.pacientes.filter((p: any) => p.id_paciente.toLowerCase().includes(t)) : d.pacientes
        return (
          <>
            <div className="barra-filtros">
              <input type="search" aria-label="Buscar paciente" placeholder="Buscar por N.° de historia" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
              <span className="suave">{num(filas.length)} pacientes</span>
            </div>
            <Tabla alta filas={filas} clave={(p: any) => p.id_paciente}
              vacio={t ? 'Ningún paciente coincide con la búsqueda.' : 'Todavía no hay pacientes. Use "Registrar paciente".'} columnas={[
                { titulo: 'N.° de historia', ver: (p: any) => <b>{p.id_paciente}</b> },
                { titulo: 'Edad', ver: (p: any) => p.edad },
                { titulo: 'Teléfono', ver: (p: any) => p.telefono || '—' },
                { titulo: 'Telegram', ver: (p: any) => <Marca tono={p.vinculacion === 'Verificado' ? 'bajo' : p.vinculacion === 'Sin vincular' ? 'neutro' : 'medio'}>{p.vinculacion}</Marca> },
                { titulo: 'Próxima cita', ver: (p: any) => (p.proxima_cita ? fecha(p.proxima_cita) : '—') },
                { titulo: 'Acciones', acciones: true, ver: (p: any) => (
                  <>
                    <BotonLlamar principal destino={{ id_paciente: p.id_paciente }} />
                    <Boton chico onClick={() => navegar(`/nueva-cita?paciente=${encodeURIComponent(p.id_paciente)}`)}>Dar cita</Boton>
                    {d.telegram && p.vinculacion !== 'Verificado' && <Boton chico disabled={ocupado} onClick={() => telegram(p.id_paciente)}>QR de Telegram</Boton>}
                    <Boton chico disabled={ocupado} onClick={() => editar(p.id_paciente)}>Editar</Boton>
                  </>
                ) },
              ]} />
          </>
        )
      }}</Contenido>
      {formulario && <Formulario {...formulario} cerrar={() => setFormulario(null)}
        registrado={(id, vinculo) => { setFormulario(null); setVinculacion({ id, vinculo }) }} />}
      {vinculacion && <Vinculacion {...vinculacion} cerrar={() => setVinculacion(null)} />}
    </>
  )
}
