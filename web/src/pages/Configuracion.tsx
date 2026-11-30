import { useState, type FormEvent } from 'react'
import { api, invalidar, useApi } from '../api'
import { Boton, Campo, Contenido, Encabezado, Nota, Seccion, useAccion, useAvisar } from '../ui'
import { num, pct } from '../formato'

const COSTOS = [
  { clave: 'sms', rotulo: 'SMS (S/)', paso: 0.001, tope: 10 },
  { clave: 'whatsapp', rotulo: 'WhatsApp (S/)', paso: 0.001, tope: 10 },
  { clave: 'llamada', rotulo: 'Llamada (S/)', paso: 0.1, tope: 100 },
  { clave: 'visita', rotulo: 'Visita domiciliaria (S/)', paso: 1, tope: 500 },
  { clave: 'consulta', rotulo: 'Valor de una consulta perdida (S/)', paso: 1, tope: 1000 },
]

function Formulario({ d }: { d: any }) {
  const [f, setF] = useState<any>({ ...d.vigente, establecimiento: d.establecimiento })
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const guardar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      await api('/configuracion', { metodo: 'PUT', cuerpo: f })
      avisar('Parámetros guardados. Los usan la web y el servicio del bot.')
      invalidar()
    })
  }
  const restablecer = () => ejecutar(async () => {
    await api('/configuracion', { metodo: 'DELETE' })
    const nuevo = await api('/configuracion')
    setF({ ...nuevo.vigente, establecimiento: nuevo.establecimiento })
    avisar('Valores del archivo restablecidos.')
    invalidar()
  })
  const capacidad = Math.round(f.capacidad * 100)
  return (
    <form className="caja pila" onSubmit={guardar}>
      <Campo rotulo={`Capacidad de llamadas: ${capacidad} % de la agenda`} ayuda="Porcentaje de las citas que el personal puede llamar.">
        <input type="range" min={5} max={50} value={capacidad} onChange={(e) => setF({ ...f, capacidad: Number(e.target.value) / 100 })} />
      </Campo>
      <div className="rejilla">
        {COSTOS.map((c) => (
          <Campo key={c.clave} rotulo={c.rotulo}>
            <input type="number" required min={c.clave === 'llamada' ? 0.001 : 0} max={c.tope} step="any" value={f[c.clave]}
              onChange={(e) => setF({ ...f, [c.clave]: e.target.value === '' ? '' : Number(e.target.value) })} />
          </Campo>
        ))}
      </div>
      <Campo rotulo="Nombre del establecimiento" ayuda="Aparece en los mensajes a los pacientes.">
        <input maxLength={80} value={f.establecimiento} onChange={(e) => setF({ ...f, establecimiento: e.target.value })} />
      </Campo>
      <div className="fila-acciones">
        <Boton type="submit" tipo="principal" ocupado={ocupado}>Aplicar cambios</Boton>
        <Boton disabled={ocupado} onClick={restablecer}>Restablecer valores del archivo</Boton>
      </div>
    </form>
  )
}

export default function Configuracion() {
  const q = useApi('/configuracion')
  return (
    <>
      <Encabezado titulo="Configuración" descripcion="Parámetros de operación del establecimiento">Los cambios los usan la web y el servicio del bot</Encabezado>
      <Contenido q={q}>{(d) => (
        <>
          <Formulario d={d} />
          <Nota>El costo de SMS corresponde a una tarifa comercial peruana; la llamada, la visita y el valor de la consulta son supuestos que deben reemplazarse por costos reales del establecimiento.</Nota>
          <div className="dos">
            <Seccion titulo="Reglas vigentes">
              <dl className="caja datos">
                <div><dt>Riesgo alto</dt><dd>probabilidad desde {pct(d.cortes.alto)}</dd></div>
                <div><dt>Riesgo medio</dt><dd>desde {pct(d.cortes.medio)}</dd></div>
                <div><dt>Plazo de confirmación</dt><dd>{d.horas} horas antes de la cita</dd></div>
                <div><dt>Reducción por mensaje</dt><dd>medida en los datos según la anticipación (literatura: {pct(d.efecto.sms, 0)})</dd></div>
                <div><dt>Reducción por llamada</dt><dd>{pct(d.efecto.llamada, 0)}</dd></div>
                <div><dt>Reducción por visita</dt><dd>{pct(d.efecto.visita, 0)}</dd></div>
              </dl>
            </Seccion>
            <Seccion titulo="Política de contacto y modelo">
              <dl className="caja datos">
                <div><dt>Citas del mismo día</dt><dd>sin recordatorio</dd></div>
                <div><dt>Llamada</dt><dd>mayor beneficio por sol, hasta la capacidad</dd></div>
                <div><dt>Visita</dt><dd>riesgo alto, sin celular, crónico o reincidente</dd></div>
                <div><dt>Algoritmo</dt><dd>{d.modelo.algoritmo} (AUC {num(d.modelo.auc, 3)})</dd></div>
                <div><dt>Datos de entrenamiento</dt><dd>{d.modelo.datos}</dd></div>
                <div><dt>Variables</dt><dd>{d.modelo.variables.join(', ')}</dd></div>
              </dl>
            </Seccion>
          </div>
        </>
      )}</Contenido>
    </>
  )
}
