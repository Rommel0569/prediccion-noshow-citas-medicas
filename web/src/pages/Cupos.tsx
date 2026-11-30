import { useState, type FormEvent } from 'react'
import { api, consulta, invalidar, useApi, useRetardo } from '../api'
import { useFuente } from '../fuente'
import { Aviso, Boton, Campo, Cifras, Contenido, Encabezado, Nota, Seccion, Selector, Tabla, useAccion, useAvisar } from '../ui'
import { fechaHora, fechaISO, num, pct, soles } from '../formato'
import { ElegirFuente, SinCitas } from './comunes'

const horaActual = () => new Date().toTimeString().slice(0, 5)

function Registro({ d, fuente }: { d: any; fuente: string }) {
  const [historia, setHistoria] = useState('')
  const [servicio, setServicio] = useState('')
  const [dia, setDia] = useState(fechaISO())
  const [hora, setHora] = useState(horaActual())
  const [resultado, setResultado] = useState<any[] | null>(null)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const referencia = dia && hora ? `${dia}T${hora}:00` : ''
  const liberables = useApi(referencia ? '/cupos/liberables' + consulta({ referencia, fuente }) : null, { cada: 20000 })
  const n = liberables.datos?.cupos.length ?? 0

  const agregar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      const r = await api('/cupos/espera', { cuerpo: { id_paciente: historia, servicio } })
      avisar(`Agregado a la lista de espera con el código ${r.id_espera}.`)
      setHistoria('')
      invalidar()
    })
  }
  const reasignar = () => ejecutar(async () => {
    const r = await api('/cupos/reasignar', { cuerpo: { referencia, fuente } })
    setResultado(r.resultado)
    avisar(r.resultado.length ? `${r.resultado.length} cupos procesados.` : 'No había cupos nuevos por reasignar.')
    invalidar()
  })
  const k = d.kpis
  return (
    <>
      {!d.hay_registro && <Aviso>Todavía no hay contactos registrados. Ejecútelos desde Agenda y contactos.</Aviso>}
      <Seccion titulo="Lista de espera">
        <form className="caja rejilla" onSubmit={agregar} style={{ marginBottom: 12, alignItems: 'end' }}>
          <Campo rotulo="N.° de historia del paciente (anonimizado)"><input required maxLength={40} value={historia} onChange={(e) => setHistoria(e.target.value)} /></Campo>
          <Campo rotulo="Especialidad">
            <select value={servicio} onChange={(e) => setServicio(e.target.value)}>
              <option value="">Cualquiera</option>
              {d.servicios.map((s: string) => <option key={s}>{s}</option>)}
            </select>
          </Campo>
          <div><Boton type="submit" ocupado={ocupado} disabled={!historia.trim()}>Agregar a la lista</Boton></div>
        </form>
        <Tabla alta filas={d.espera} clave={(f: any) => f.id_espera} vacio="La lista de espera está vacía." columnas={[
          { titulo: 'Código', ver: (f: any) => f.id_espera },
          { titulo: 'N.° de historia', ver: (f: any) => f.id_paciente },
          { titulo: 'Especialidad', ver: (f: any) => f.servicio || 'Cualquiera' },
          { titulo: 'Ingreso', ver: (f: any) => fechaHora(f.ingreso) },
          { titulo: 'Estado', ver: (f: any) => f.estado },
        ]} />
      </Seccion>
      <Seccion titulo="Liberar y reasignar">
        <div className="caja pila">
          <div className="rejilla" style={{ alignItems: 'end' }}>
            <Campo rotulo="Fecha de evaluación"><input type="date" value={dia} onChange={(e) => setDia(e.target.value)} /></Campo>
            <Campo rotulo="Hora"><input type="time" value={hora} onChange={(e) => setHora(e.target.value)} /></Campo>
            <p>{liberables.datos ? <><b>{num(n)}</b> cupos liberables a esa fecha y hora</> : liberables.error || 'Calculando…'}</p>
            <div><Boton tipo="principal" ocupado={ocupado} disabled={!n} onClick={reasignar}>Liberar y reasignar cupos</Boton></div>
          </div>
          {resultado && resultado.length > 0 && (
            <Tabla filas={resultado} clave={(f: any) => f.id_cita} columnas={[
              { titulo: 'N.° de cita', ver: (f: any) => f.id_cita },
              { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita },
              { titulo: 'Especialidad', ver: (f: any) => f.servicio || '—' },
              { titulo: 'Motivo', largo: true, ver: (f: any) => f.motivo },
              { titulo: 'Paciente en espera', ver: (f: any) => f.id_espera ?? '—' },
              { titulo: 'Resultado', largo: true, ver: (f: any) => f.resultado },
            ]} />
          )}
        </div>
      </Seccion>
      <Seccion titulo="Resultado acumulado">
        <Cifras items={[
          { rotulo: 'Cupos liberados', valor: num(k.liberados) },
          { rotulo: 'Cupos reasignados', valor: num(k.reasignados), detalle: 'con un paciente en espera' },
          { rotulo: 'Ofertas aceptadas', valor: num(k.aceptados) },
          { rotulo: 'Tasa de reutilización', valor: k.liberados ? pct(k.aceptados / k.liberados, 0) : '—', detalle: 'aceptadas sobre liberados' },
        ]} />
        {k.liberados > 0 && (
          <div style={{ marginTop: 12 }}>
            <Tabla alta filas={d.reasignaciones} clave={(f: any) => f.id} columnas={[
              { titulo: 'Código', ver: (f: any) => f.id },
              { titulo: 'N.° de cita', ver: (f: any) => f.id_cita },
              { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita },
              { titulo: 'Especialidad', ver: (f: any) => f.servicio || '—' },
              { titulo: 'Motivo', largo: true, ver: (f: any) => f.motivo },
              { titulo: 'Paciente en espera', ver: (f: any) => f.id_espera },
              { titulo: 'Fecha', ver: (f: any) => fechaHora(f.creado) },
              { titulo: 'Estado', ver: (f: any) => f.estado.replace(/_/g, ' ') },
            ]} />
          </div>
        )}
      </Seccion>
    </>
  )
}

function Simulacion({ fuente }: { fuente: string }) {
  const [n, setN] = useState(150)
  const q = useApi('/cupos/simulacion' + consulta({ fuente, n: useRetardo(n, 350) }))
  return (
    <>
      <Seccion titulo="Simulación">
        <div className="caja">
          <Campo rotulo={`Pacientes en lista de espera simulada: ${n}`}>
            <input type="range" min={0} max={500} step={10} value={n} onChange={(e) => setN(Number(e.target.value))} />
          </Campo>
          <Nota>El paciente confirma con probabilidad igual a 1 menos su riesgo y la lista de espera es ficticia. No usa respuestas reales.</Nota>
        </div>
      </Seccion>
      <Contenido q={q}>{(d) => {
        if (d.vacia) return <SinCitas />
        const r = d.resumen, t = d.impacto
        return (
          <>
            <Seccion titulo="Resultado">
              <Cifras items={[
                { rotulo: 'Cupos liberados', valor: num(r.cupos_liberados) },
                { rotulo: 'Cupos reasignados', valor: num(r.cupos_reasignados) },
                { rotulo: 'Tasa de reutilización', valor: pct(r.tasa_reutilizacion, 0) },
                { rotulo: 'Asistencias recuperadas', valor: num(r.asistencias_recuperadas_esperadas), detalle: 'estimadas' },
              ]} />
            </Seccion>
            <div className="dos">
              <Seccion titulo="Cupos (primeros 100)">
                <Tabla alta filas={d.detalle} clave={(f: any) => f.id_cita} columnas={[
                  { titulo: 'N.° de cita', ver: (f: any) => f.id_cita },
                  { titulo: 'Fecha de cita', ver: (f: any) => f.fecha_cita },
                  { titulo: 'Paciente en espera', ver: (f: any) => f.id_espera ?? 'Sin candidato' },
                  { titulo: 'Días en espera', ver: (f: any) => f.dias_en_espera ?? '—', num: true },
                ]} />
              </Seccion>
              <Seccion titulo="Impacto de la agenda">
                <dl className="caja datos">
                  <div><dt>Inasistencias esperadas sin intervención</dt><dd>{num(t.inasistencias_esperadas_sin_intervencion, 1)}</dd></div>
                  <div><dt>Evitadas por el contacto</dt><dd>{num(t.inasistencias_evitadas, 1)}</dd></div>
                  <div><dt>Asistencias recuperadas por reasignación</dt><dd>{num(t.asistencias_recuperadas_por_reasignacion, 1)}</dd></div>
                  <div><dt>Costo de contacto</dt><dd>{soles(t.costo_total_contacto)}</dd></div>
                  <div><dt>Valor de consultas recuperadas</dt><dd>{soles(t.valor_consultas_recuperadas)}</dd></div>
                </dl>
              </Seccion>
            </div>
          </>
        )
      }}</Contenido>
    </>
  )
}

export default function Cupos() {
  const [fuente] = useFuente()
  const q = useApi('/cupos', { cada: 10000 })
  const [modo, setModo] = useState<'registro' | 'simulacion'>('registro')
  return (
    <>
      <Encabezado titulo="Confirmaciones y cupos" descripcion="Liberación de cupos no confirmados y reasignación a la lista de espera">
        <ElegirFuente actual={fuente || undefined} />
        <Selector nombre="Origen de las respuestas" valor={modo} cambiar={setModo}
          opciones={[{ valor: 'registro', texto: 'Registro de contactos' }, { valor: 'simulacion', texto: 'Simulación' }]} />
      </Encabezado>
      <ol className="pasos">
        <li>Contacto<span>Cada cita priorizada recibe la acción asignada en la agenda.</span></li>
        <li>Confirmación<span>El paciente confirma, cancela o reprograma. El plazo es de {q.datos?.horas ?? 24} horas antes de la cita.</span></li>
        <li>Reasignación<span>El cupo liberado pasa a quien más tiempo espera en la misma especialidad.</span></li>
      </ol>
      {modo === 'registro'
        ? <Contenido q={q}>{(d) => <Registro d={d} fuente={fuente} />}</Contenido>
        : <Simulacion fuente={fuente} />}
    </>
  )
}
