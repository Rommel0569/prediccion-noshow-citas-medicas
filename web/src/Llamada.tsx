import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { LoaderCircle, Phone, Smartphone } from 'lucide-react'
import { api, invalidar, useApi } from './api'
import { Aviso, Boton, Contenido, Dialogo, Nota, useAccion, useAvisar } from './ui'
import { fecha, RESPUESTAS } from './formato'

export interface Destino { id_paciente: string; id_cita?: string; id_pendiente?: number }

const Llamar = createContext<(d: Destino) => void>(() => {})
/** Abre la ventana de llamada de un paciente desde cualquier pantalla. */
export const useLlamar = () => useContext(Llamar)

export function BotonLlamar({ destino, principal }: { destino: Destino; principal?: boolean }) {
  const llamar = useLlamar()
  return (
    <Boton chico tipo={principal ? 'principal' : 'secundario'} onClick={() => llamar(destino)}
      aria-label={`Llamar al paciente ${destino.id_paciente}`}>
      <Phone size={14} />Llamar
    </Boton>
  )
}

function Ventana({ destino, cerrar }: { destino: Destino; cerrar: () => void }) {
  const q = useApi(`/pacientes/${encodeURIComponent(destino.id_paciente)}`)
  const [llamada, setLlamada] = useState<{ id_contacto: number; mensaje: string; mensaje_propio: boolean } | null>(null)
  const [estado, setEstado] = useState<{ texto: string; segundos: number; final: boolean } | null>(null)
  const [fallo, setFallo] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const [llamando, setLlamando] = useState(false)
  const avisar = useAvisar()
  const navegar = useNavigate()

  // sigue el estado de la llamada hasta que termina (o durante dos minutos como máximo)
  useEffect(() => {
    if (!llamada) return
    let vivo = true
    let intentos = 0
    let temporizador: ReturnType<typeof setTimeout>
    const consultar = async () => {
      try {
        const e = await api(`/llamadas/${llamada.id_contacto}`)
        if (!vivo) return
        setEstado(e)
        if (e.final) { invalidar(); return }
      } catch { /* se reintenta */ }
      if (vivo && ++intentos < 60) temporizador = setTimeout(consultar, 2000)
    }
    temporizador = setTimeout(consultar, 1500)
    return () => { vivo = false; clearTimeout(temporizador) }
  }, [llamada])

  async function llamarDesdeLaWeb() {
    setLlamando(true); setFallo(''); setEstado(null); setLlamada(null)
    try {
      setLlamada(await api('/llamadas', { cuerpo: { id_paciente: destino.id_paciente, id_cita: destino.id_cita ?? '' } }))
      invalidar()
    } catch (e) { setFallo((e as Error).message) } finally { setLlamando(false) }
  }

  const anotar = (respuesta: string, idCita: string) => ejecutar(async () => {
    await api('/llamadas/resultado', {
      cuerpo: {
        id_paciente: destino.id_paciente, respuesta, id_cita: idCita,
        id_llamada: llamada?.id_contacto ?? null, id_pendiente: destino.id_pendiente ?? null,
      },
    })
    avisar(respuesta === 'sin_respuesta' ? 'Anotado: no contestó. Queda pendiente para volver a llamar.' : `Anotado: ${RESPUESTAS[respuesta].toLowerCase()}.`)
    invalidar()
    cerrar()
    if (respuesta === 'reprogramo' && idCita) navegar(`/nueva-cita?paciente=${encodeURIComponent(destino.id_paciente)}&reemplaza=${encodeURIComponent(idCita)}`)
  })

  return (
    <Dialogo titulo={`Llamar al paciente ${destino.id_paciente}`} cerrar={cerrar}>
      <Contenido q={q}>{(d) => {
        const cita = d.citas.find((c: any) => c.id_cita === destino.id_cita) ?? d.citas[0]
        const telefono: string = d.telefono_autorizado
        if (!telefono) return <Aviso tono="alerta">Este paciente no tiene un teléfono autorizado. Edite sus datos en Pacientes.</Aviso>
        return (
          <>
            <p className="telefono">{telefono}</p>
            <p className="suave">{cita ? `Cita: ${fecha(cita.fecha_cita)}, ${cita.servicio} (${cita.turno.toLowerCase()})` : 'Sin citas próximas'}</p>
            <div className="fila-acciones">
              <Boton tipo="principal" ocupado={llamando} disabled={!d.twilio || (!!llamada && !estado?.final)} onClick={llamarDesdeLaWeb}>
                <Phone size={16} />{llamada ? 'Volver a llamar' : 'Llamar desde la web'}
              </Boton>
              {!d.oculto && <a className="boton boton-secundario" href={`tel:${telefono}`}><Smartphone size={16} />Marcar desde mi teléfono</a>}
            </div>
            {d.oculto && <Nota>El número se muestra oculto porque la web está abierta sin contraseña.</Nota>}
            {!d.twilio && <Nota>Las llamadas desde la web no están configuradas. Marque desde su teléfono y anote la respuesta.</Nota>}
            {fallo && <Aviso tono="error">{fallo}</Aviso>}
            {llamada && (
              <Aviso tono={estado?.final ? (estado.texto === 'Finalizada' ? 'ok' : 'alerta') : 'info'}>
                <span className="estado-llamada">
                  {!estado?.final && <LoaderCircle size={16} className="gira" />}
                  <b>{estado?.texto ?? 'Marcando'}</b>
                  {estado?.final && estado.segundos > 0 && <span>duró {estado.segundos} s</span>}
                </span>
                {llamada.mensaje_propio
                  ? 'El paciente escucha el mensaje de abajo. Con una cuenta de prueba de Twilio, antes oye un aviso en inglés y debe pulsar una tecla.'
                  : 'Twilio reproduce el audio configurado para esta cuenta, no el mensaje de abajo.'}
              </Aviso>
            )}
            <h3>Qué decir</h3>
            <blockquote>{llamada?.mensaje ?? cita?.guion ?? d.guion}</blockquote>
            <h3>Anotar la respuesta</h3>
            <div className="fila-acciones">
              {cita && <>
                <Boton disabled={ocupado} onClick={() => anotar('confirmo', cita.id_cita)}>Confirmó que asistirá</Boton>
                <Boton disabled={ocupado} onClick={() => anotar('cancelo', cita.id_cita)}>Canceló la cita</Boton>
                <Boton disabled={ocupado} onClick={() => anotar('reprogramo', cita.id_cita)}>Pide reprogramar</Boton>
              </>}
              {!cita && <Boton disabled={ocupado} onClick={() => anotar('atendido', '')}>Contestó</Boton>}
              <Boton disabled={ocupado} onClick={() => anotar('sin_respuesta', cita?.id_cita ?? '')}>No contestó</Boton>
            </div>
          </>
        )
      }}</Contenido>
    </Dialogo>
  )
}

export function ProveedorLlamada({ children }: { children: ReactNode }) {
  const [destino, setDestino] = useState<Destino | null>(null)
  return (
    <Llamar.Provider value={setDestino}>
      {children}
      {destino && <Ventana destino={destino} cerrar={() => setDestino(null)} />}
    </Llamar.Provider>
  )
}
