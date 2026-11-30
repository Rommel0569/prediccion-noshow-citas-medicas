import { api, invalidar } from '../api'
import { useAccion, useAvisar, useConfirmar } from '../ui'
import { fecha } from '../formato'

/** Confirmar, cancelar o registrar la asistencia de una cita (pide confirmación antes de cancelar). */
export function useCambiarCita() {
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const confirmar = useConfirmar()
  const cambiar = async (cita: { id_cita: string; id_paciente: string; fecha_cita: string }, estado: 'confirmada' | 'cancelada' | 'atendida' | 'no_asistio') => {
    if (estado === 'cancelada') {
      const seguro = await confirmar({
        titulo: 'Cancelar la cita', aceptar: 'Cancelar la cita', peligro: true,
        texto: `Se cancelará la cita del paciente ${cita.id_paciente} del ${fecha(cita.fecha_cita)}. El cupo podrá ofrecerse a la lista de espera.`,
      })
      if (!seguro) return
    }
    ejecutar(async () => {
      await api(`/citas/${encodeURIComponent(cita.id_cita)}/estado`, { cuerpo: { estado } })
      avisar({ confirmada: 'Cita confirmada.', cancelada: 'Cita cancelada.', atendida: 'Asistencia registrada.', no_asistio: 'Inasistencia registrada.' }[estado])
      invalidar()
    })
  }
  return [ocupado, cambiar] as const
}
