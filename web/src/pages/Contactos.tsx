import { useState } from 'react'
import { Download } from 'lucide-react'
import { api, invalidar, useApi } from '../api'
import { Aviso, Boton, Cifras, Contenido, Encabezado, Marca, Nota, Tabla, useAccion, useAvisar } from '../ui'
import { CANALES, ESTADOS_CONTACTO, fecha, fechaHora, num, RESPUESTAS, TIPOS } from '../formato'

export default function Contactos() {
  const q = useApi('/contactos', { cada: 8000 })
  const [buscar, setBuscar] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const consultar = () => ejecutar(async () => {
    const r = await api('/contactos/consultar', { metodo: 'POST' })
    avisar(`Respuestas nuevas: ${r.nuevas}.`)
    invalidar()
  })
  return (
    <>
      <Encabezado titulo="Contactos realizados" descripcion="Mensajes y llamadas hechos a los pacientes, y qué respondieron">
        <a className="boton boton-secundario" href="/api/contactos/csv" download><Download size={15} />Descargar (CSV)</a>
      </Encabezado>
      <Contenido q={q}>{(d) => {
        const t = buscar.trim().toLowerCase()
        const filas = t ? d.historial.filter((c: any) => c.id_paciente.toLowerCase().includes(t)) : d.historial
        return (
          <>
            {d.telegram && !d.bot_activo && (
              <Aviso tono="alerta">El bot está detenido: las respuestas de Telegram no llegan solas. <Boton chico ocupado={ocupado} onClick={consultar}>Consultar respuestas</Boton></Aviso>
            )}
            <Cifras items={[
              { rotulo: 'Contactos hechos', valor: num(d.kpis.realizados) },
              { rotulo: 'Confirmaron', valor: num(d.kpis.confirmaron) },
              { rotulo: 'Cancelaron', valor: num(d.kpis.cancelaron) },
              { rotulo: 'Piden reprogramar', valor: num(d.kpis.reprogramaron) },
            ]} />
            <div className="barra-filtros">
              <input type="search" aria-label="Buscar paciente" placeholder="Buscar por N.° de historia" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
            </div>
            <Tabla alta filas={filas} clave={(c: any) => c.id} vacio="Todavía no hay contactos registrados." columnas={[
              { titulo: 'Cuándo', ver: (c: any) => fechaHora(c.enviado_en ?? c.creado) },
              { titulo: 'Paciente', ver: (c: any) => <b>{c.id_paciente}</b> },
              { titulo: 'Cita', ver: (c: any) => fecha(c.fecha_cita) },
              { titulo: 'Medio', ver: (c: any) => CANALES[c.canal] ?? c.canal },
              { titulo: 'Para', ver: (c: any) => TIPOS[c.tipo] ?? c.tipo },
              { titulo: 'Estado', ver: (c: any) => <Marca tono={c.estado === 'error' ? 'alto' : c.estado === 'pendiente_manual' ? 'medio' : 'neutro'}>{ESTADOS_CONTACTO[c.estado] ?? c.estado}</Marca> },
              { titulo: 'Respuesta', ver: (c: any) => RESPUESTAS[c.respuesta] ?? '—' },
              { titulo: 'Problema', largo: true, ver: (c: any) => c.error || '' },
            ]} />
            {d.total > d.historial.length && <Nota>Se muestran los {num(d.historial.length)} más recientes de {num(d.total)}; la descarga incluye todos.</Nota>}
          </>
        )
      }}</Contenido>
    </>
  )
}
