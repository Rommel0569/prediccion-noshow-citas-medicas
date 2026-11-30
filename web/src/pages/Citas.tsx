import { useState } from 'react'
import { api, invalidar, useApi } from '../api'
import { Aviso, Boton, Cifras, Contenido, Encabezado, Nota, Seccion, Selector, Tabla, useAccion, useAvisar } from '../ui'
import { ESTADOS_CITA, num } from '../formato'

type Marca = '' | 'si' | 'no'

export default function Citas() {
  const q = useApi('/citas', { cada: 15000 })
  const [marcas, setMarcas] = useState<Record<string, Marca>>({})
  const [buscar, setBuscar] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const marcados = Object.entries(marcas).filter(([, v]) => v)
  const guardar = () => ejecutar(async () => {
    const r = await api('/citas/asistencia', { cuerpo: marcados.map(([id_cita, v]) => ({ id_cita, asistio: v === 'si' })) })
    avisar(`${r.guardados} resultados guardados.`)
    setMarcas({})
    invalidar()
  })
  return (
    <>
      <Encabezado titulo="Citas registradas" descripcion="Citas agendadas en el sistema y registro de la asistencia real" />
      <Contenido q={q}>{(d) => {
        if (!d.total) return <Aviso>Todavía no hay citas registradas. Agéndelas desde Programación de citas.</Aviso>
        const c = d.conteo
        const t = buscar.trim().toLowerCase()
        const filas = t ? d.citas.filter((f: any) => `${f.id_cita} ${f.id_paciente} ${f.servicio}`.toLowerCase().includes(t)) : d.citas
        return (
          <>
            <Cifras items={[
              { rotulo: 'Citas registradas', valor: num(d.total) },
              { rotulo: 'Agendadas', valor: num(c.agendada ?? 0) },
              { rotulo: 'Confirmadas', valor: num(c.confirmada ?? 0) },
              { rotulo: 'Canceladas o a reprogramar', valor: num((c.cancelada ?? 0) + (c.reprogramacion_solicitada ?? 0)) },
              { rotulo: 'Inasistencias registradas', valor: num(c.no_asistio ?? 0) },
            ]} />
            <Seccion titulo="Registrar asistencia" accion={d.vencidas.length > 0 && (
              <Boton tipo="principal" ocupado={ocupado} disabled={!marcados.length} onClick={guardar}>Guardar asistencia</Boton>
            )}>
              <Tabla alta filas={d.vencidas} clave={(f: any) => f.id_cita} vacio="No hay citas pendientes de registrar." columnas={[
                { titulo: 'N.° de historia', ver: (f: any) => f.id_paciente },
                { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita },
                { titulo: 'Especialidad', ver: (f: any) => f.servicio || '—' },
                { titulo: 'Resultado', ver: (f: any) => (
                  <Selector<Marca> nombre={`Resultado de la cita ${f.id_cita}`} valor={marcas[f.id_cita] ?? ''}
                    cambiar={(v) => setMarcas((m) => ({ ...m, [f.id_cita]: v }))}
                    opciones={[{ valor: '', texto: 'Pendiente' }, { valor: 'si', texto: 'Asistió' }, { valor: 'no', texto: 'No asistió' }]} />
                ) },
              ]} />
              <Nota>Cada inasistencia se suma al historial del paciente y el sistema la usa para evaluar sus próximas citas.</Nota>
            </Seccion>
            <Seccion titulo="Todas las citas" accion={<input style={{ maxWidth: 280 }} type="search" aria-label="Buscar cita" placeholder="Buscar cita, historia o especialidad" value={buscar} onChange={(e) => setBuscar(e.target.value)} />}>
              <Tabla alta filas={filas} clave={(f: any) => f.id_cita} vacio="Ninguna cita coincide con la búsqueda." columnas={[
                { titulo: 'N.° de cita', ver: (f: any) => f.id_cita },
                { titulo: 'N.° de historia', ver: (f: any) => f.id_paciente },
                { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita },
                { titulo: 'Especialidad', ver: (f: any) => f.servicio || '—' },
                { titulo: 'Turno', ver: (f: any) => f.turno || '—' },
                { titulo: 'Estado', ver: (f: any) => ESTADOS_CITA[f.estado] ?? f.estado },
              ]} />
              {d.total > d.citas.length && <Nota>Se muestran las {num(d.citas.length)} citas más recientes de {num(d.total)}.</Nota>}
            </Seccion>
          </>
        )
      }}</Contenido>
    </>
  )
}
