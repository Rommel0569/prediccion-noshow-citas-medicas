import { useCallback, useEffect, useRef, useState } from 'react'

export class ErrorApi extends Error {
  estado: number
  constructor(mensaje: string, estado: number) { super(mensaje); this.estado = estado }
}

export const SESION_VENCIDA = 'sesion-vencida'

export async function api<T = any>(ruta: string, opciones: { metodo?: string; cuerpo?: unknown; csv?: Blob } = {}): Promise<T> {
  const { cuerpo, csv } = opciones
  const metodo = opciones.metodo ?? (cuerpo !== undefined || csv ? 'POST' : 'GET')
  let r: Response
  try {
    r = await fetch('/api' + ruta, {
      method: metodo,
      headers: csv ? { 'Content-Type': 'text/csv' } : cuerpo !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: csv ?? (cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined),
    })
  } catch {
    throw new ErrorApi('No hay conexión con el servidor. Revise su red e inténtelo de nuevo.', 0)
  }
  const datos = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && ruta !== '/sesion') window.dispatchEvent(new Event(SESION_VENCIDA))
    const d = datos?.detail
    const mensaje = typeof d === 'string' ? d : Array.isArray(d) ? 'Revise los datos ingresados.' : `El servidor respondió con un error (${r.status}).`
    throw new ErrorApi(mensaje, r.status)
  }
  return datos as T
}

export function consulta(parametros: Record<string, string | number | boolean | undefined>) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(parametros)) if (v !== undefined && v !== '') p.set(k, String(v))
  const t = p.toString()
  return t ? '?' + t : ''
}

// Caché en memoria: al volver a una pantalla se muestra lo último al instante y se actualiza por detrás.
const cache = new Map<string, unknown>()
const oyentes = new Set<() => void>()

/** Llamar después de guardar algo: descarta lo cacheado y recarga lo que está en pantalla. */
export function invalidar() {
  cache.clear()
  oyentes.forEach((f) => f())
}

export function useApi<T = any>(ruta: string | null, opciones: { cada?: number } = {}) {
  const [estado, setEstado] = useState<{ datos?: T; error: string; cargando: boolean }>(
    () => ({ datos: ruta ? (cache.get(ruta) as T | undefined) : undefined, error: '', cargando: false }))
  const turno = useRef(0)
  const enCurso = useRef(false)

  const cargar = useCallback(async () => {
    if (!ruta) return
    const mio = ++turno.current
    enCurso.current = true
    setEstado((e) => ({ ...e, cargando: true }))
    try {
      const d = await api<T>(ruta)
      cache.set(ruta, d)
      if (mio === turno.current) setEstado({ datos: d, error: '', cargando: false })
    } catch (x) {
      if (mio === turno.current) setEstado((e) => ({ ...e, error: (x as Error).message, cargando: false }))
    } finally {
      if (mio === turno.current) enCurso.current = false
    }
  }, [ruta])

  useEffect(() => {
    if (!ruta) { turno.current++; setEstado({ datos: undefined, error: '', cargando: false }); return }
    const guardado = cache.get(ruta) as T | undefined
    // mientras llega lo nuevo se conserva lo anterior (sin parpadeos)
    setEstado((e) => ({ datos: guardado ?? e.datos, error: '', cargando: true }))
    cargar()
    oyentes.add(cargar)
    return () => { oyentes.delete(cargar) }
  }, [ruta, cargar])

  useEffect(() => {
    if (!opciones.cada || !ruta) return
    // no se acumulan peticiones si el servidor tarda, ni se consulta con la pestaña oculta
    const t = setInterval(() => { if (!document.hidden && !enCurso.current) cargar() }, opciones.cada)
    return () => clearInterval(t)
  }, [opciones.cada, ruta, cargar])

  return { ...estado, recargar: cargar }
}

/** Devuelve el valor solo cuando deja de cambiar durante `ms`. */
export function useRetardo<T>(valor: T, ms = 300) {
  const [v, setV] = useState(valor)
  useEffect(() => {
    const t = setTimeout(() => setV(valor), ms)
    return () => clearTimeout(t)
  }, [valor, ms])
  return v
}
