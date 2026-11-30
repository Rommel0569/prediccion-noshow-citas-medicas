import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, invalidar, useApi, useRetardo } from '../api'
import { Aviso, Boton, Campo, ElegirPaciente, Encabezado, Esqueleto, Nota, Riesgo, Selector, useAccion, useAvisar } from '../ui'
import { fecha, fechaISO } from '../formato'

export default function NuevaCita() {
  const [parametros] = useSearchParams()
  const reemplaza = parametros.get('reemplaza') ?? ''
  const pacientes = useApi('/pacientes')
  const catalogos = useApi('/catalogos')
  const [paciente, setPaciente] = useState(parametros.get('paciente') ?? '')
  const [dia, setDia] = useState(fechaISO(7))
  const [servicio, setServicio] = useState('')
  const [turno, setTurno] = useState<'Mañana' | 'Tarde'>('Mañana')
  const [riesgo, setRiesgo] = useState<any>(null)
  const [error, setError] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const navegar = useNavigate()
  const lista: any[] = pacientes.datos?.pacientes ?? []
  const registrado = lista.some((p) => p.id_paciente === paciente.trim())
  const servicios: string[] = catalogos.datos?.servicios ?? []
  const ficha = useApi(reemplaza && registrado ? `/pacientes/${encodeURIComponent(paciente.trim())}` : null)
  const anterior = ficha.datos?.citas.find((c: any) => c.id_cita === reemplaza)
  useEffect(() => { if (anterior) { setServicio(anterior.servicio); setTurno(anterior.turno) } }, [anterior?.id_cita])

  const consulta = useRetardo(registrado && dia ? JSON.stringify({ id_paciente: paciente.trim(), fecha_cita: dia }) : '', 200)
  useEffect(() => {
    if (!consulta) { setRiesgo(null); setError(''); return }
    let vigente = true
    api('/evaluar', { cuerpo: JSON.parse(consulta) })
      .then((r) => { if (vigente) { setRiesgo(r); setError('') } })
      .catch((e) => { if (vigente) { setRiesgo(null); setError(e.message) } })
    return () => { vigente = false }
  }, [consulta])

  const agendar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      await api('/citas', { cuerpo: { id_paciente: paciente.trim(), fecha_cita: dia, servicio: servicio || servicios[0], turno, reemplaza } })
      avisar(reemplaza ? 'Cita reprogramada.' : `Cita agendada para el ${fecha(dia)}.`)
      invalidar()
      navegar('/citas')
    })
  }
  const tope = riesgo ? Math.max(...riesgo.factores.map((f: any) => Math.abs(f.aporte)), 1e-9) : 1

  return (
    <>
      <Encabezado titulo={reemplaza ? 'Reprogramar cita' : 'Nueva cita'}
        descripcion="Elija paciente y fecha: el sistema estima el riesgo de que falte y qué conviene hacer" />
      {reemplaza && anterior && <Aviso>Reemplaza la cita del {fecha(anterior.fecha_cita)} ({anterior.servicio}). Al guardar, ese cupo queda libre.</Aviso>}
      <div className="dos-columnas">
        <form className="caja pila" onSubmit={agendar}>
          <ElegirPaciente valor={paciente} cambiar={setPaciente} pacientes={lista} />
          {paciente.trim() && pacientes.datos && !registrado && <Aviso tono="alerta">Ese número no está registrado. <Link to="/pacientes">Registrar al paciente</Link></Aviso>}
          <Campo rotulo="Fecha de la cita"><input type="date" required min={fechaISO()} value={dia} onChange={(e) => setDia(e.target.value)} /></Campo>
          <Campo rotulo="Especialidad">
            <select value={servicio || servicios[0] || ''} onChange={(e) => setServicio(e.target.value)}>
              {servicios.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Campo>
          <div className="campo"><span>Turno</span>
            <div><Selector nombre="Turno" valor={turno} cambiar={setTurno} opciones={[{ valor: 'Mañana', texto: 'Mañana' }, { valor: 'Tarde', texto: 'Tarde' }]} /></div>
          </div>
          <div><Boton type="submit" tipo="principal" ocupado={ocupado} disabled={!registrado || !dia}>{reemplaza ? 'Guardar nueva fecha' : 'Agendar cita'}</Boton></div>
        </form>

        <div className="caja pila" aria-live="polite">
          <h2>Riesgo de inasistencia</h2>
          {error && <Aviso tono="alerta">{error}</Aviso>}
          {!error && !riesgo && (consulta ? <Esqueleto /> : <Nota>Aparecerá cuando elija un paciente registrado y una fecha.</Nota>)}
          {riesgo && (
            <>
              <div><Riesgo nivel={riesgo.nivel} valor={riesgo.probabilidad} /></div>
              <p><b>{riesgo.accion}</b>{riesgo.momento !== '—' && <small>{riesgo.momento}</small>}</p>
              <Nota>Antecedentes: {riesgo.citas_previas} citas registradas, {riesgo.faltas_previas} inasistencias.</Nota>
              {riesgo.factores.length > 0 && (
                <>
                  <h3>Por qué</h3>
                  <ul className="factores">
                    {riesgo.factores.map((f: any) => (
                      <li key={f.etiqueta}>
                        <span>{f.etiqueta}: {f.valor}</span>
                        <span className="pista"><i className={f.aporte > 0 ? 'fondo-alto' : 'fondo-bajo'} style={{ width: `${(Math.abs(f.aporte) / tope) * 100}%` }} /></span>
                        <b className={f.aporte > 0 ? 'texto-alto' : 'texto-bajo'}>{f.aporte > 0 ? 'sube' : 'baja'}</b>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </>
  )
}
