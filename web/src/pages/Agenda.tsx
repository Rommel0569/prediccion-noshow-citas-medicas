import { useEffect, useState, type ChangeEvent } from 'react'
import { Download } from 'lucide-react'
import { api, consulta, invalidar, useApi, useRetardo } from '../api'
import { useFuente } from '../fuente'
import { Aviso, Boton, Campo, Casilla, Cifras, Contenido, Encabezado, Nota, Seccion, Tabla, useAccion, useAvisar } from '../ui'
import { ACCIONES, fechaISO, NIVELES, num, pct, TIPOS } from '../formato'
import { COLUMNAS_AGENDA, ElegirFuente, SinCitas } from './comunes'

function Envio({ fuente }: { fuente: string }) {
  const [p, setP] = useState({ referencia: fechaISO(), limite: 25, ignorar_ventana: false, llamada_automatica: false })
  const [autoriza, setAutoriza] = useState(false)
  const [plan, setPlan] = useState<any>(null)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const cuerpo = useRetardo(JSON.stringify({ ...p, fuente }), 300)
  useEffect(() => {
    let vigente = true
    api('/agenda/plan', { cuerpo: JSON.parse(cuerpo) })
      .then((r) => { if (vigente) { setPlan(r); setError('') } })
      .catch((e) => { if (vigente) setError(e.message) })
    return () => { vigente = false }
  }, [cuerpo, version])
  const enviar = () => ejecutar(async () => {
    const r = await api('/agenda/ejecutar', { cuerpo: { ...p, fuente, autoriza } })
    avisar('Contactos ejecutados: ' + (Object.entries(r.resultado).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${v}`).join(', ') || 'ninguno') + '.')
    r.errores.forEach((e: string) => avisar(e, true))
    setAutoriza(false)
    setVersion((v) => v + 1)
    invalidar()
  })
  return (
    <Seccion titulo="Envío de contactos">
      <div className="caja pila">
        {plan && !plan.hay_canales && <Aviso>No hay canales configurados. Las llamadas y visitas se gestionan con el personal; para enviar mensajes configure Telegram o Twilio en Canales de contacto.</Aviso>}
        <div className="rejilla">
          <Campo rotulo="Fecha de referencia" ayuda="Desde ella se calcula la ventana (72 h para confirmar, 48 h para recordar)."><input type="date" value={p.referencia} onChange={(e) => e.target.value && setP({ ...p, referencia: e.target.value })} /></Campo>
          <Campo rotulo="Máximo de contactos a ejecutar" ayuda="Tope de seguridad por ejecución."><input type="number" min={1} max={5000} value={p.limite} onChange={(e) => setP({ ...p, limite: Math.min(5000, Math.max(1, Number(e.target.value))) })} /></Campo>
          <div className="pila">
            <Casilla valor={p.ignorar_ventana} cambiar={(v) => setP({ ...p, ignorar_ventana: v })}>Ignorar la ventana de tiempo (solo pruebas)</Casilla>
            {plan?.twilio && <Casilla valor={p.llamada_automatica} cambiar={(v) => setP({ ...p, llamada_automatica: v })}>Llamada automática si hay teléfono registrado</Casilla>}
          </div>
        </div>
        {error && <Aviso tono="error">{error}</Aviso>}
        {!plan && !error && <Nota>Calculando el plan de contactos…</Nota>}
        {plan && (plan.total === 0 ? <p>No hay contactos previstos en esta agenda.</p> : (
          <>
            <Tabla filas={plan.resumen} clave={(r: any) => r.tipo + r.estado} columnas={[
              { titulo: 'Tipo', ver: (r: any) => r.tipo },
              { titulo: 'Estado', ver: (r: any) => r.estado },
              { titulo: 'Cantidad', ver: (r: any) => num(r.cantidad), num: true },
            ]} />
            <p><b>{num(plan.listos)}</b> contactos listos; se ejecutarán como máximo <b>{num(Math.min(plan.listos, p.limite))}</b>.
              {plan.listos > 0 && ' Destino: ' + Object.entries(plan.destinos).map(([k, v]) => `${k} (${num(v as number)})`).join(', ') + '.'}</p>
            <Casilla valor={autoriza} cambiar={setAutoriza}>Confirmo el envío a pacientes con consentimiento registrado</Casilla>
            <div><Boton tipo="principal" ocupado={ocupado} disabled={!autoriza || !plan.listos} onClick={enviar}>Ejecutar contactos</Boton></div>
            <details>
              <summary>Detalle del plan (primeros {num(plan.detalle.length)})</summary>
              <Tabla alta filas={plan.detalle} clave={(r: any) => r.id_cita + r.tipo} columnas={[
                { titulo: 'N.° de cita', ver: (r: any) => r.id_cita },
                { titulo: 'N.° de historia', ver: (r: any) => r.id_paciente },
                { titulo: 'Tipo', ver: (r: any) => TIPOS[r.tipo] },
                { titulo: 'Destino', ver: (r: any) => r.destino },
                { titulo: 'Estado', ver: (r: any) => r.estado },
                { titulo: 'Fecha de cita', ver: (r: any) => r.fecha_cita },
              ]} />
            </details>
            <Nota>El seguimiento está en Registro de contactos.</Nota>
          </>
        ))}
      </div>
    </Seccion>
  )
}

const todas = (m: object) => Object.keys(m)

export default function Agenda() {
  const [fuente, setFuente] = useFuente()
  const [niveles, setNiveles] = useState<string[]>(todas(NIVELES))
  const [acciones, setAcciones] = useState<string[]>(todas(ACCIONES))
  const [buscar, setBuscar] = useState('')
  const [pagina, setPagina] = useState(1)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const texto = useRetardo(buscar, 250)
  const filtros = {
    fuente, buscar: texto,
    niveles: niveles.length === todas(NIVELES).length ? '' : niveles.join(',') || 'ninguno-elegido',
    acciones: acciones.length === todas(ACCIONES).length ? '' : acciones.join(',') || 'ninguna-elegida',
  }
  const q = useApi('/agenda' + consulta({ ...filtros, pagina }))
  const alternar = (lista: string[], poner: (l: string[]) => void, v: string) => {
    poner(lista.includes(v) ? lista.filter((x) => x !== v) : [...lista, v])
    setPagina(1)
  }

  const subir = (e: ChangeEvent<HTMLInputElement>) => {
    const archivo = e.target.files?.[0]
    e.target.value = ''
    if (!archivo) return
    ejecutar(async () => {
      const r = await api('/agenda/archivo' + consulta({ nombre: archivo.name }), { csv: archivo })
      setFuente(r.fuente)
      setPagina(1)
      avisar(`${r.nombre}: ${num(r.citas)} citas cargadas.`)
    })
  }

  return (
    <>
      <Encabezado titulo="Agenda y contactos" descripcion="Cola de contactos priorizada por riesgo y beneficio esperado">
        <ElegirFuente actual={q.datos?.fuente} />
        <label className="boton boton-secundario">
          {ocupado ? 'Cargando…' : 'Cargar agenda (CSV)'}
          <input type="file" accept=".csv,text/csv" className="solo-lectores" onChange={subir} disabled={ocupado} />
        </label>
      </Encabezado>
      <Contenido q={q}>{(d) => {
        if (d.vacia) return <SinCitas />
        const a = d.acciones
        return (
          <>
            {d.canal_simulado && <Nota>El archivo no incluye el canal de contacto disponible: aquí se asigna con las proporciones de conectividad del INEI (II trimestre 2025).</Nota>}
            <Cifras items={[
              { rotulo: 'Citas en agenda', valor: num(d.total) },
              { rotulo: 'Llamadas', valor: num(a.llamada ?? 0), detalle: `capacidad: ${pct(d.capacidad, 0)} de la agenda` },
              { rotulo: 'Mensajes', valor: num((a.whatsapp ?? 0) + (a.sms ?? 0)) },
              { rotulo: 'Visitas domiciliarias', valor: num(a.visita ?? 0) },
              { rotulo: 'Sin acción', valor: num(a.ninguno ?? 0) },
            ]} />
            <Seccion titulo="Cola de trabajo" accion={<a className="boton boton-secundario" href={'/api/agenda/csv' + consulta(filtros)} download><Download size={15} />Exportar a CSV</a>}>
              <div className="fila-acciones" style={{ marginBottom: 10 }}>
                <div className="selector" role="group" aria-label="Nivel de riesgo">
                  {Object.entries(NIVELES).map(([k, v]) => <button type="button" key={k} aria-pressed={niveles.includes(k)} onClick={() => alternar(niveles, setNiveles, k)}>{v}</button>)}
                </div>
                <div className="selector" role="group" aria-label="Acción asignada">
                  {Object.entries(ACCIONES).map(([k, v]) => <button type="button" key={k} aria-pressed={acciones.includes(k)} onClick={() => alternar(acciones, setAcciones, k)}>{v}</button>)}
                </div>
                <input style={{ maxWidth: 220 }} type="search" aria-label="Buscar N.° de cita" placeholder="Buscar N.° de cita" value={buscar} onChange={(e) => { setBuscar(e.target.value); setPagina(1) }} />
              </div>
              <Tabla columnas={COLUMNAS_AGENDA} filas={d.filas} clave={(f: any) => f.id_cita} vacio="Ninguna cita coincide con los filtros." />
              <div className="paginas">
                <span>{num(d.filtradas)} de {num(d.total)} citas. Las citas con llamada se ordenan primero.</span>
                <div className="fila-acciones">
                  <Boton disabled={d.pagina <= 1} onClick={() => setPagina(d.pagina - 1)}>Anterior</Boton>
                  <span>Página {num(d.pagina)} de {num(d.paginas)}</span>
                  <Boton disabled={d.pagina >= d.paginas} onClick={() => setPagina(d.pagina + 1)}>Siguiente</Boton>
                </div>
              </div>
            </Seccion>
            <Envio fuente={d.fuente} />
          </>
        )
      }}</Contenido>
    </>
  )
}
