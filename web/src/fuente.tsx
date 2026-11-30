import { createContext, useContext, useState, type ReactNode } from 'react'

// Origen de la agenda elegido por el usuario ("" = el que decida el servidor); se recuerda en la pestaña.
const Fuente = createContext<[string, (f: string) => void]>(['', () => {}])
export const useFuente = () => useContext(Fuente)

export function ProveedorFuente({ children }: { children: ReactNode }) {
  const [fuente, set] = useState(() => {
    try { return sessionStorage.getItem('fuente') ?? '' } catch { return '' }
  })
  const cambiar = (f: string) => {
    set(f)
    try { sessionStorage.setItem('fuente', f) } catch { /* sin almacenamiento */ }
  }
  return <Fuente.Provider value={[fuente, cambiar]}>{children}</Fuente.Provider>
}
