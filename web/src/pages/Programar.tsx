import { useEffect, useState } from 'react'
import { api, consulta, invalidar, useApi, useRetardo } from '../api'
import { Aviso, Boton, Campo, Casilla, Encabezado, Esqueleto, Nota, Riesgo, Selector, useAccion, useAvisar } from '../ui'
import { ACCIONES, CANAL_DISPONIBLE, fechaISO, pct, soles } from '../formato'

const BASE = { edad: 35, faltas_previas: 0, zona: '', subsidio: false, hipertension: false, diabetes: false }

export default function Programar() {
  const catalogos = useApi('/catalogos')
  const [historia, setHistoria] = useState('')
  const [fReg, setFReg] = useState(fechaISO())
  const [fCita, setFCita] = useState(fechaISO(15))
  const [datos, setDatos] = useState(BASE)
  const [canal, setCanal] = useState('whatsapp')
  const [especialidad, setEspecialidad] = useState('')
  const [turno, setTurno] = useState<'Mañana' | 'Tarde'>('Mañana')
  const [servicioCita, setServicioCita] = useState('')
  const [resultado, setResultado] = useState<any>(null)
  const [error, setError] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const poner = (c: Partial<typeof BASE>) => setDatos((a) => ({ ...a, ...c }))

  const id = useRetardo(historia.trim(), 300)
  const ficha = useApi(id && fCita ? `/pacientes/${encodeURIComponent(id)}/ficha${consulta({ fecha_cita: fCita })}` : null)
  const hallada = id ? ficha.datos?.ficha : null

  // al encontrar al paciente, sus datos se rellenan solos
  const huella = hallada ? JSON.stringify(hallada) : ''
  useEffect(() => {
    if (!huella) return
    const h = JSON.parse(huella)
    setDatos({ edad: h.edad, faltas_previas: h.faltas_previas, zona: h.zona, subsidio: h.subsidio, hipertension: h.hipertension, diabetes: h.diabetes })
  }, [huella])

  const caso = useRetardo(JSON.stringify({
    ...datos, fecha_registro: fReg, fecha_cita: fCita, canal_disponible: canal, servicio: especialidad, turno_tarde: turno === 'Tarde',
  }), 180)
  useEffect(() => {
    let vigente = true
    const c = JSON.parse(caso)
    if (!c.fecha_registro || !c.fecha_cita) { setResultado(null); setError('Complete las dos fechas.'); return }
    api('/evaluar', { cuerpo: c })
      .then((r) => { if (vigente) { setResultado(r); setError('') } })
      .catch((e) => { if (vigente) { setResultado(null); setError(e.message) } })
    return () => { vigente = false }
  }, [caso])

  function ejemplo(tipo: 'alto' | 'bajo') {
    setHistoria(catalogos.datos.ejemplos[tipo])
    setFReg(fechaISO())
    setFCita(fechaISO(tipo === 'alto' ? 15 : 1))
  }
  const servicios: string[] = catalogos.datos?.servicios ?? []
  const agendar = () => ejecutar(async () => {
    const r = await api('/citas', { cuerpo: { id_paciente: historia.trim(), fecha_cita: fCita, fecha_registro: fReg, servicio: servicioCita || servicios[0], turno } })
    avisar(`Cita ${r.id_cita} agendada. El sistema la gestionará solo.`)
    invalidar()
  })
  const registrado = id !== '' && id === historia.trim() && ficha.datos?.registrado
  const tope = resultado ? Math.max(...resultado.factores.map((y: any) => Math.abs(y.aporte)), 1e-9) : 1

  return (
    <>
      <Encabezado titulo="Programación de citas" descripcion="Evaluación del riesgo de inasistencia al momento de agendar" />
      <div className="programar">
        <div className="pila">
          <div className="caja pila">
            <div className="fila-acciones">
              <span>Probar con un caso:</span>
              <Boton disabled={!catalogos.datos} onClick={() => ejemplo('alto')}>Con inasistencias reiteradas</Boton>
              <Boton disabled={!catalogos.datos} onClick={() => ejemplo('bajo')}>Sin inasistencias</Boton>
            </div>
            <Campo rotulo="N.° de historia clínica (anonimizado)">
              <input value={historia} maxLength={40} onChange={(e) => setHistoria(e.target.value)} placeholder="Escriba el número para traer sus datos" />
            </Campo>
            <div className="rejilla">
              <Campo rotulo="Fecha de registro de la cita"><input type="date" value={fReg} onChange={(e) => setFReg(e.target.value)} /></Campo>
              <Campo rotulo="Fecha de la cita"><input type="date" value={fCita} onChange={(e) => setFCita(e.target.value)} /></Campo>
            </div>
            {id !== '' && ficha.datos && !ficha.cargando && (hallada
              ? <Aviso tono="ok">Historial encontrado: {hallada.citas_previas} citas previas, {hallada.faltas_previas} inasistencias. Última cita: {hallada.ultima_cita ?? 'sin registro'}.</Aviso>
              : <Aviso tono="alerta">El número no figura en el historial. Complete los datos manualmente (paciente nuevo).</Aviso>)}
          </div>
          <div className="caja pila">
            <div className="rejilla">
              <Campo rotulo="Edad"><input type="number" min={0} max={110} value={datos.edad} onChange={(e) => poner({ edad: Number(e.target.value) })} /></Campo>
              <Campo rotulo="Inasistencias previas"><input type="number" min={0} max={500} value={datos.faltas_previas} onChange={(e) => poner({ faltas_previas: Number(e.target.value) })} /></Campo>
              <Campo rotulo="Zona de residencia">
                <select value={catalogos.datos?.zonas.includes(datos.zona) ? datos.zona : ''} onChange={(e) => poner({ zona: e.target.value })}>
                  <option value="">(otra / desconocida)</option>
                  {catalogos.datos?.zonas.map((z: string) => <option key={z}>{z}</option>)}
                </select>
              </Campo>
              <Campo rotulo="Canal de contacto disponible">
                <select value={canal} onChange={(e) => setCanal(e.target.value)}>
                  {Object.entries(CANAL_DISPONIBLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Campo>
              {catalogos.datos?.especialidades_modelo.length > 0 && (
                <Campo rotulo="Especialidad (modelo)">
                  <select value={especialidad} onChange={(e) => setEspecialidad(e.target.value)}>
                    <option value="">(sin dato)</option>
                    {catalogos.datos.especialidades_modelo.map((z: string) => <option key={z}>{z}</option>)}
                  </select>
                </Campo>
              )}
            </div>
            <div className="fila-acciones">
              <Casilla valor={datos.subsidio} cambiar={(subsidio) => poner({ subsidio })}>Seguro subsidiado</Casilla>
              <Casilla valor={datos.hipertension} cambiar={(hipertension) => poner({ hipertension })}>Hipertensión</Casilla>
              <Casilla valor={datos.diabetes} cambiar={(diabetes) => poner({ diabetes })}>Diabetes</Casilla>
            </div>
          </div>
        </div>

        <div className="pila" aria-live="polite">
          {error && <Aviso tono="alerta">{error}</Aviso>}
          {!resultado && !error && <Esqueleto />}
          {resultado && (
            <>
              <div className="caja">
                <h2>Riesgo de inasistencia</h2>
                <div className={`resultado-valor texto-${resultado.nivel}`}>{pct(resultado.probabilidad)}<Riesgo nivel={resultado.nivel} /></div>
                <div className="escala" title="Las marcas indican los cortes de riesgo medio y alto">
                  <i className={`fondo-${resultado.nivel}`} style={{ width: `${Math.min(resultado.probabilidad, 1) * 100}%` }} />
                  <u style={{ left: `${resultado.cortes.medio * 100}%` }} /><u style={{ left: `${resultado.cortes.alto * 100}%` }} />
                </div>
                <dl className="datos">
                  <div><dt>Con la intervención recomendada</dt><dd><b>{pct(resultado.con_intervencion)}</b></dd></div>
                  <div><dt>Anticipación de la cita</dt><dd>{resultado.dias} días</dd></div>
                </dl>
              </div>
              <div className="caja">
                <h2>Acción recomendada</h2>
                <p><b>{resultado.accion}</b></p>
                <dl className="datos">
                  <div><dt>Canal</dt><dd>{ACCIONES[resultado.canal]}</dd></div>
                  <div><dt>Momento</dt><dd>{resultado.momento}</dd></div>
                  <div><dt>Costo estimado</dt><dd>{soles(resultado.costo)}</dd></div>
                </dl>
              </div>
              {resultado.factores.length > 0 && (
                <div className="caja pila">
                  <h2>Factores determinantes</h2>
                  <ul className="barras">
                    {resultado.factores.map((x: any) => (
                      <li key={x.etiqueta}>
                        <span>{x.etiqueta}: {x.valor}</span>
                        <span className="pista"><i className={x.aporte > 0 ? 'fondo-alto' : 'fondo-bajo'} style={{ width: `${(Math.abs(x.aporte) / tope) * 100}%` }} /></span>
                        <b className={x.aporte > 0 ? 'texto-alto' : 'texto-bajo'}>{x.aporte > 0 ? 'sube' : 'baja'}</b>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="caja pila">
                <h2>Agendar esta cita</h2>
                {!registrado ? <Nota>Para agendar, el paciente debe estar registrado en Admisión de pacientes.</Nota> : (
                  <>
                    <Campo rotulo="Especialidad">
                      <select value={servicioCita || servicios[0]} onChange={(e) => setServicioCita(e.target.value)}>
                        {servicios.map((s) => <option key={s}>{s}</option>)}
                      </select>
                    </Campo>
                    <div className="fila-acciones">
                      <Selector nombre="Turno" valor={turno} cambiar={setTurno} opciones={[{ valor: 'Mañana', texto: 'Mañana' }, { valor: 'Tarde', texto: 'Tarde' }]} />
                      <Boton tipo="principal" ocupado={ocupado} onClick={agendar}>Agendar cita</Boton>
                    </div>
                  </>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </>
  )
}
