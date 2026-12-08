import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useApi } from '../api'
import { Boton, Contenido, Encabezado, Marca, Nota, Riesgo, Selector, Tabla } from '../ui'
import { BotonLlamar } from '../Llamada'
import { BotonMensaje } from '../Mensaje'
import { useCambiarCita } from './acciones'
import { ESTADOS_CITA, fecha, fechaISO, num } from '../formato'

type Vista = 'proximas' | 'asistencia' | 'todas'
const VIGENTES = ['agendada', 'confirmada', 'reprogramacion_solicitada']

export default function Citas() {
  const q = useApi('/citas', { cada: 12000 })
  const [vista, setVista] = useState<Vista>('proximas')
  const [buscar, setBuscar] = useState('')
  const [ocupado, cambiar] = useCambiarCita()
  const navegar = useNavigate()
  const hoy = fechaISO()
  return (
    <>
      <Encabezado titulo="Citas" descripcion="Confirme, reprograme o cancele, y registre quién asistió">
        <Boton tipo="principal" onClick={() => navegar('/nueva-cita')}>Nueva cita</Boton>
      </Encabezado>
      <Contenido q={q}>{(d) => {
        const grupos: Record<Vista, any[]> = {
          proximas: d.citas.filter((c: any) => c.fecha_cita >= hoy && VIGENTES.includes(c.estado)),
          asistencia: d.citas.filter((c: any) => c.fecha_cita <= hoy && ['agendada', 'confirmada'].includes(c.estado)),
          todas: d.citas,
        }
        const t = buscar.trim().toLowerCase()
        const filas = t ? grupos[vista].filter((c) => `${c.id_paciente} ${c.servicio}`.toLowerCase().includes(t)) : grupos[vista]
        return (
          <>
            <div className="barra-filtros">
              <Selector<Vista> nombre="Qué citas ver" valor={vista} cambiar={setVista} opciones={[
                { valor: 'proximas', texto: `Próximas (${num(grupos.proximas.length)})` },
                { valor: 'asistencia', texto: `Registrar asistencia (${num(grupos.asistencia.length)})` },
                { valor: 'todas', texto: 'Todas' },
              ]} />
              <input type="search" aria-label="Buscar cita" placeholder="Buscar paciente o especialidad" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
            </div>
            <Tabla alta filas={filas} clave={(c: any) => c.id_cita}
              vacio={t ? 'Ninguna cita coincide con la búsqueda.' : vista === 'asistencia' ? 'No hay asistencias por registrar.' : 'No hay citas. Use "Nueva cita".'} columnas={[
                { titulo: 'Paciente', ver: (c: any) => <b>{c.id_paciente}</b> },
                { titulo: 'Fecha', ver: (c: any) => fecha(c.fecha_cita) },
                { titulo: 'Especialidad', ver: (c: any) => c.servicio || '—' },
                { titulo: 'Hora', ver: (c: any) => c.hora || c.turno || '—' },
                { titulo: 'Estado', ver: (c: any) => <Marca tono={['confirmada', 'atendida'].includes(c.estado) ? 'bajo' : c.estado === 'no_asistio' ? 'alto' : c.estado === 'reprogramacion_solicitada' ? 'medio' : 'neutro'}>{ESTADOS_CITA[c.estado] ?? c.estado}</Marca> },
                ...(vista === 'proximas' ? [{ titulo: 'Riesgo de faltar', ver: (c: any) => <Riesgo nivel={c.nivel} valor={c.probabilidad} /> }] : []),
                { titulo: 'Acciones', acciones: true, ver: (c: any) => {
                  const vigente = VIGENTES.includes(c.estado)
                  if (vista === 'asistencia' || (vigente && c.fecha_cita < hoy)) {
                    return ['agendada', 'confirmada'].includes(c.estado) && (
                      <>
                        <Boton chico tipo="principal" disabled={ocupado} onClick={() => cambiar(c, 'atendida')}>Asistió</Boton>
                        <Boton chico disabled={ocupado} onClick={() => cambiar(c, 'no_asistio')}>No asistió</Boton>
                      </>
                    )
                  }
                  return vigente && (
                    <>
                      {c.con_telefono && <BotonLlamar destino={{ id_paciente: c.id_paciente, id_cita: c.id_cita }} />}
                      <BotonMensaje id_paciente={c.id_paciente} id_cita={c.id_cita} />
                      {c.estado !== 'confirmada' && <Boton chico disabled={ocupado} onClick={() => cambiar(c, 'confirmada')}>Confirmar</Boton>}
                      <Boton chico onClick={() => navegar(`/nueva-cita?paciente=${encodeURIComponent(c.id_paciente)}&reemplaza=${encodeURIComponent(c.id_cita)}`)}>Reprogramar</Boton>
                      <Boton chico disabled={ocupado} onClick={() => cambiar(c, 'cancelada')}>Cancelar</Boton>
                    </>
                  )
                } },
              ]} />
            {d.total > d.citas.length && <Nota>Se muestran {num(d.citas.length)} de {num(d.total)} citas.</Nota>}
            {vista === 'asistencia' && <Nota>Cada inasistencia queda en el historial del paciente y se usa para estimar el riesgo de sus próximas citas.</Nota>}
          </>
        )
      }}</Contenido>
    </>
  )
}
