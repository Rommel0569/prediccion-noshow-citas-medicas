import { useState } from 'react'
import { Download } from 'lucide-react'
import { api, invalidar, useApi } from '../api'
import { Aviso, Boton, Cifras, Contenido, Encabezado, Marca, Nota, Seccion, Tabla, useAccion, useAvisar } from '../ui'
import { CANALES, ESTADOS_CONTACTO, fechaHora, num, RESPUESTAS, TIPOS } from '../formato'

export default function Registro() {
  const q = useApi('/contactos', { cada: 8000 })
  const [marcas, setMarcas] = useState<Record<number, string>>({})
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const marcados = Object.entries(marcas).filter(([, v]) => v)
  const guardar = () => ejecutar(async () => {
    const r = await api('/contactos/resultados', { cuerpo: marcados.map(([id, respuesta]) => ({ id: Number(id), respuesta })) })
    avisar(`${r.guardados} resultados guardados.`)
    setMarcas({})
    invalidar()
  })
  const consultar = () => ejecutar(async () => {
    const r = await api('/contactos/consultar', { metodo: 'POST' })
    avisar(`Respuestas nuevas procesadas: ${r.nuevas}.`)
    invalidar()
  })
  return (
    <>
      <Encabezado titulo="Registro de contactos" descripcion="Seguimiento de envíos, respuestas y gestiones pendientes del personal">
        {q.datos?.telegram && !q.datos.bot_activo && <Boton ocupado={ocupado} onClick={consultar}>Consultar respuestas</Boton>}
      </Encabezado>
      <Contenido q={q}>{(d) => (
        <>
          {d.telegram && !d.bot_activo && <Aviso tono="alerta">El bot está detenido: las respuestas no llegan solas hasta que se encienda.</Aviso>}
          <Cifras items={[
            { rotulo: 'Contactos realizados', valor: num(d.kpis.realizados) },
            { rotulo: 'Con respuesta', valor: num(d.kpis.con_respuesta) },
            { rotulo: 'Confirmaron', valor: num(d.kpis.confirmaron) },
            { rotulo: 'Cancelaron', valor: num(d.kpis.cancelaron) },
            { rotulo: 'Reprogramaron', valor: num(d.kpis.reprogramaron) },
            { rotulo: 'Pendientes del personal', valor: num(d.kpis.pendientes) },
          ]} />
          <Nota>El bot atiende las respuestas de forma continua y esta vista se actualiza sola.</Nota>
          <Seccion titulo="Llamadas y visitas pendientes" accion={d.pendientes.length > 0 && (
            <Boton tipo="principal" ocupado={ocupado} disabled={!marcados.length} onClick={guardar}>Guardar resultados</Boton>
          )}>
            <Tabla alta filas={d.pendientes} clave={(f: any) => f.id} vacio="No hay gestiones pendientes." columnas={[
              { titulo: 'Tipo', ver: (f: any) => TIPOS[f.tipo] ?? f.tipo },
              { titulo: 'N.° de cita', ver: (f: any) => f.id_cita || '—' },
              { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita || '—' },
              { titulo: 'N.° de historia', ver: (f: any) => f.id_paciente },
              { titulo: 'Teléfono', ver: (f: any) => f.telefono || 'No registrado' },
              { titulo: 'Motivo', largo: true, ver: (f: any) => f.referencia || '—' },
              { titulo: 'Resultado', ver: (f: any) => (
                <select aria-label={`Resultado de la gestión ${f.id}`} value={marcas[f.id] ?? ''} onChange={(e) => setMarcas((m) => ({ ...m, [f.id]: e.target.value }))}>
                  <option value="">Pendiente</option>
                  {Object.entries(RESPUESTAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              ) },
            ]} />
          </Seccion>
          <Seccion titulo="Historial de contactos" accion={d.total > 0 && <a className="boton boton-secundario" href="/api/contactos/csv" download><Download size={15} />Exportar a CSV</a>}>
            <Tabla alta filas={d.historial} clave={(f: any) => f.id} vacio="Todavía no se registraron contactos." columnas={[
              { titulo: 'Fecha', ver: (f: any) => fechaHora(f.enviado_en ?? f.creado) },
              { titulo: 'N.° de cita', ver: (f: any) => f.id_cita || '—' },
              { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita || '—' },
              { titulo: 'Canal', ver: (f: any) => CANALES[f.canal] ?? f.canal },
              { titulo: 'Tipo', ver: (f: any) => TIPOS[f.tipo] ?? f.tipo },
              { titulo: 'Estado', ver: (f: any) => <Marca tono={f.estado === 'error' ? 'alto' : f.estado === 'pendiente_manual' ? 'medio' : 'neutro'}>{ESTADOS_CONTACTO[f.estado] ?? f.estado}</Marca> },
              { titulo: 'Respuesta', ver: (f: any) => RESPUESTAS[f.respuesta] ?? 'Sin respuesta aún' },
              { titulo: 'Detalle', largo: true, ver: (f: any) => f.error || '' },
            ]} />
            {d.total > d.historial.length && <Nota>Se muestran los {num(d.historial.length)} más recientes de {num(d.total)}; la exportación incluye todos.</Nota>}
          </Seccion>
        </>
      )}</Contenido>
    </>
  )
}
