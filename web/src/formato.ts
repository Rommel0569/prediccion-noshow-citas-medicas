export type Nivel = 'alto' | 'medio' | 'bajo'

export const NIVELES: Record<Nivel, string> = { alto: 'Alto', medio: 'Medio', bajo: 'Bajo' }
export const ACCIONES: Record<string, string> = {
  llamada: 'Llamada telefónica', whatsapp: 'WhatsApp', sms: 'SMS', visita: 'Visita domiciliaria', ninguno: 'Sin contacto',
}
export const CANAL_DISPONIBLE: Record<string, string> = { whatsapp: 'WhatsApp', sms_voz: 'SMS / llamadas', ninguno: 'Sin celular' }
export const ESTADOS_CITA: Record<string, string> = {
  agendada: 'Agendada', confirmada: 'Confirmada', cancelada: 'Cancelada', reprogramacion_solicitada: 'Reprogramación solicitada',
  atendida: 'Atendida', no_asistio: 'No asistió',
}
export const RESPUESTAS: Record<string, string> = {
  confirmo: 'Confirmó', cancelo: 'Canceló', reprogramo: 'Reprogramó', sin_respuesta: 'Sin respuesta',
}
export const TIPOS: Record<string, string> = {
  confirmacion: 'Confirmación', recordatorio: 'Recordatorio', llamada: 'Llamada', visita: 'Visita', consulta: 'Consulta del paciente',
}
export const CANALES: Record<string, string> = {
  telegram: 'Telegram', sms: 'SMS', llamada: 'Llamada', visita: 'Visita', personal: 'Personal', telefono: 'Teléfono',
}
export const ESTADOS_CONTACTO: Record<string, string> = {
  enviado: 'Enviado', realizado: 'Realizado', pendiente_manual: 'Pendiente', error: 'Error',
}

/** Formato numérico en español: 12 345,6 */
export function num(x: number | null | undefined, dec = 0) {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const [e, d] = Math.abs(x).toFixed(dec).split('.')
  const signo = x < 0 && Number(x.toFixed(dec)) !== 0 ? '−' : ''
  return signo + e.replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + (d ? ',' + d : '')
}
export const pct = (x: number | null | undefined, dec = 1) => (x === null || x === undefined ? '—' : num(x * 100, dec) + ' %')
export const soles = (x: number | null | undefined, dec = 2) => (x === null || x === undefined ? '—' : 'S/ ' + num(x, dec))
export const fechaHora = (s?: string | null) => (s ? s.replace('T', ' ').slice(0, 16) : '—')

/** Fecha local en formato AAAA-MM-DD, desplazada `dias`. */
export function fechaISO(dias = 0) {
  const d = new Date()
  d.setDate(d.getDate() + dias)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 10)
}
