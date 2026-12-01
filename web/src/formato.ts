export type Nivel = 'alto' | 'medio' | 'bajo'

export const NIVELES: Record<Nivel, string> = { alto: 'Alto', medio: 'Medio', bajo: 'Bajo' }
export const ESTADOS_CITA: Record<string, string> = {
  agendada: 'Sin confirmar', confirmada: 'Confirmada', cancelada: 'Cancelada', reprogramacion_solicitada: 'Pide reprogramar',
  atendida: 'Asistió', no_asistio: 'No asistió',
}
export const RESPUESTAS: Record<string, string> = {
  confirmo: 'Confirmó', cancelo: 'Canceló', reprogramo: 'Pide reprogramar', sin_respuesta: 'No contestó', atendido: 'Contestó',
}
export const TIPOS: Record<string, string> = {
  confirmacion: 'Pedir confirmación', recordatorio: 'Recordar la cita', llamada: 'Llamar', visita: 'Visita domiciliaria',
  consulta: 'Pide hablar con una persona', recordatorio_24h: 'Recordar el día anterior',
}
export const CANALES: Record<string, string> = {
  telegram: 'Telegram', sms: 'SMS', llamada: 'Llamada', visita: 'Visita', personal: 'Personal', confirmacion: 'Por definir', recordatorio: 'Por definir',
}
export const ESTADOS_CONTACTO: Record<string, string> = {
  enviado: 'Enviado', realizado: 'Atendido', pendiente_manual: 'Pendiente', error: 'Falló',
}
export const ESTADOS_ESPERA: Record<string, string> = { esperando: 'Esperando', ofrecido: 'Se le ofreció un cupo' }
export const ESTADOS_OFERTA: Record<string, string> = {
  ofrecida: 'Esperando respuesta', aceptada: 'Aceptada', rechazada: 'Rechazada', asignada_manual: 'Avisar al paciente',
}

/** Formato numérico en español: 12 345 */
export const num = (x: number | null | undefined) =>
  x === null || x === undefined ? '—' : String(Math.round(x)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
export const pct = (x: number | null | undefined) => (x === null || x === undefined ? '—' : `${Math.round(x * 100)} %`)
export const fechaHora = (s?: string | null) => (s ? `${fecha(s)} ${s.slice(11, 16)}` : '—')

const DIAS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb']
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic']
/** "2026-12-05" -> "sáb 5 dic" (con el año solo si no es el actual). */
export function fecha(s?: string | null) {
  if (!s) return '—'
  const [a, m, d] = s.slice(0, 10).split('-').map(Number)
  const f = new Date(a, m - 1, d)
  return `${DIAS[f.getDay()]} ${d} ${MESES[m - 1]}${a === new Date().getFullYear() ? '' : ` ${a}`}`
}

/** Fecha local en formato AAAA-MM-DD, desplazada `dias`. */
export function fechaISO(dias = 0) {
  const d = new Date()
  d.setDate(d.getDate() + dias)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 10)
}
