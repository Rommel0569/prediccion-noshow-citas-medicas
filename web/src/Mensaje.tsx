import { useState } from 'react'
import { MessageSquare, Send } from 'lucide-react'
import { api, invalidar, useApi } from './api'
import { Aviso, Boton, Contenido, Dialogo, Nota, useAccion, useAvisar } from './ui'

function Cuerpo({ id_paciente, id_cita, cerrar }: { id_paciente: string; id_cita: string; cerrar: () => void }) {
  const q = useApi(`/pacientes/${encodeURIComponent(id_paciente)}`)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const enviar = (canal: 'telegram' | 'sms') => ejecutar(async () => {
    const r = await api(`/citas/${encodeURIComponent(id_cita)}/mensaje`, { cuerpo: { canal } })
    avisar(canal === 'telegram' ? 'Mensaje enviado por Telegram.'
      : r.plantilla ? 'SMS enviado. En la cuenta de prueba llega la plantilla de Twilio en inglés.' : 'SMS enviado.')
    invalidar()
    cerrar()
  })
  return (
    <Contenido q={q}>{(d) => {
      const cita = d.citas.find((c: any) => c.id_cita === id_cita)
      return (
        <>
          <h3>Mensaje</h3>
          <blockquote>{cita?.mensaje ?? 'La cita ya no está vigente.'}</blockquote>
          {!d.telegram_verificado && <Aviso>Este paciente aún no vinculó su Telegram. Genere el código QR en Pacientes.</Aviso>}
          <div className="fila-acciones" style={{ marginTop: 14 }}>
            <Boton tipo="principal" ocupado={ocupado} disabled={!cita || !d.telegram_verificado} onClick={() => enviar('telegram')}>
              <Send size={16} />Enviar por Telegram
            </Boton>
            {d.twilio && <Boton ocupado={ocupado} disabled={!cita || !d.telefono_autorizado} onClick={() => enviar('sms')}>
              <MessageSquare size={16} />Enviar por SMS
            </Boton>}
          </div>
          <Nota>Por Telegram el paciente puede confirmar, cancelar o reprogramar desde el mismo mensaje.</Nota>
        </>
      )
    }}</Contenido>
  )
}

export function BotonMensaje({ id_paciente, id_cita }: { id_paciente: string; id_cita: string }) {
  const [abierto, setAbierto] = useState(false)
  return (
    <>
      <Boton chico onClick={() => setAbierto(true)}><MessageSquare size={14} />Enviar mensaje</Boton>
      {abierto && (
        <Dialogo titulo={`Enviar mensaje al paciente ${id_paciente}`} cerrar={() => setAbierto(false)}>
          <Cuerpo id_paciente={id_paciente} id_cita={id_cita} cerrar={() => setAbierto(false)} />
        </Dialogo>
      )}
    </>
  )
}
