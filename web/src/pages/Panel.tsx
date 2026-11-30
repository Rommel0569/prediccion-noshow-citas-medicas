import { Link } from 'react-router-dom'
import { consulta, useApi } from '../api'
import { useFuente } from '../fuente'
import { Barras, Cifras, Contenido, Encabezado, Nota, Seccion, Tabla } from '../ui'
import { ACCIONES, NIVELES, num, pct, soles, type Nivel } from '../formato'
import { COLUMNAS_AGENDA, ElegirFuente, SinCitas } from './comunes'

const ORDEN: Nivel[] = ['alto', 'medio', 'bajo']

/** Toda la agenda ordenada por riesgo; la línea marca hasta dónde alcanzan las llamadas. */
function Franja({ niveles, total, capacidad }: { niveles: Record<string, number>; total: number; capacidad: number }) {
  return (
    <div className="caja">
      <div className="franja">
        <div className="franja-barra">
          {ORDEN.map((n) => (niveles[n] ? <i key={n} className={`fondo-${n}`} style={{ flexGrow: niveles[n], flexBasis: 0 }} /> : null))}
        </div>
        <div className={capacidad > 0.6 ? 'franja-corte derecha' : 'franja-corte'} style={{ left: `${capacidad * 100}%` }}>
          <span>Capacidad de llamadas: {pct(capacidad, 0)}</span>
        </div>
      </div>
      <div className="leyenda">
        {ORDEN.map((n) => (
          <span key={n}><i className={`fondo-${n}`} />Riesgo {NIVELES[n].toLowerCase()}: <b>{num(niveles[n] ?? 0)}</b> ({pct((niveles[n] ?? 0) / total, 0)})</span>
        ))}
      </div>
    </div>
  )
}

export default function Panel() {
  const [fuente] = useFuente()
  const q = useApi('/panel' + consulta({ fuente }), { cada: 20000 })
  return (
    <>
      <Encabezado titulo="Panel de control" descripcion="Resumen operativo de la agenda en gestión">
        <ElegirFuente actual={q.datos?.fuente} />
      </Encabezado>
      <Contenido q={q}>{(d) => {
        if (d.vacia) return <SinCitas />
        const r = d.resumen
        const c: Record<string, number> = r.por_canal
        const llamadas = c.llamada ?? 0, mensajes = (c.whatsapp ?? 0) + (c.sms ?? 0), visitas = c.visita ?? 0
        return (
          <>
            <Cifras items={[
              { rotulo: 'Citas en agenda', valor: num(r.citas) },
              { rotulo: 'Inasistencias esperadas', valor: num(r.inasistencias_esperadas_sin_intervencion), detalle: 'sin intervención' },
              { rotulo: 'Inasistencias evitables', valor: num(r.inasistencias_evitadas), detalle: `${num(r.reduccion_relativa * 100)} % menos con el contacto recomendado` },
              { rotulo: 'Contactos asignados', valor: num(llamadas + mensajes + visitas), detalle: `${num(llamadas)} llamadas, ${num(mensajes)} mensajes, ${num(visitas)} visitas` },
              { rotulo: 'Costo de contacto', valor: soles(r.costo_total_contacto) },
            ]} />
            <Seccion titulo="Riesgo de la agenda">
              <Franja niveles={r.por_nivel} total={r.citas} capacidad={d.capacidad} />
            </Seccion>
            <div className="dos">
              <Seccion titulo="Citas por acción asignada">
                <div className="caja">
                  <Barras datos={['llamada', 'whatsapp', 'sms', 'visita', 'ninguno'].filter((k) => c[k] !== undefined)
                    .map((k) => ({ rotulo: ACCIONES[k], valor: c[k], destacado: k !== 'ninguno' }))} />
                </div>
              </Seccion>
              <Seccion titulo="Resumen económico">
                <dl className="caja datos">
                  <div><dt>Costo por inasistencia evitada</dt><dd>{soles(r.costo_por_inasistencia_evitada)}</dd></div>
                  <div><dt>Valor de consultas recuperadas ({soles(d.valor_consulta)} por consulta)</dt><dd>{soles(r.valor_consultas_recuperadas, 0)}</dd></div>
                  <div><dt>Beneficio neto estimado</dt><dd><b>{soles(r.valor_consultas_recuperadas - r.costo_total_contacto, 0)}</b></dd></div>
                </dl>
                <Nota>La efectividad de los mensajes se midió en los datos; la de la llamada y la visita proviene de la literatura. El valor por consulta es un supuesto del establecimiento.</Nota>
              </Seccion>
            </div>
            <Seccion titulo="Citas con atención prioritaria" accion={<Link to="/contactos">Abrir la agenda completa</Link>}>
              <Tabla columnas={COLUMNAS_AGENDA.filter((x) => !['Edad', 'Canal disponible', 'Costo (S/)'].includes(x.titulo))}
                filas={d.prioridad} clave={(f: any) => f.id_cita} vacio="No hay citas con llamada asignada." />
            </Seccion>
          </>
        )
      }}</Contenido>
    </>
  )
}
