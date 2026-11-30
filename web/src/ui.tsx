import { createContext, useCallback, useContext, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { LoaderCircle } from 'lucide-react'
import { NIVELES, num, type Nivel } from './formato'

export function Encabezado({ titulo, descripcion, children }: { titulo: string; descripcion: string; children?: ReactNode }) {
  return (
    <header className="encabezado">
      <div>
        <h1>{titulo}</h1>
        <p>{descripcion}</p>
      </div>
      {children && <div className="encabezado-der">{children}</div>}
    </header>
  )
}

export function Seccion({ titulo, accion, children }: { titulo: string; accion?: ReactNode; children: ReactNode }) {
  return (
    <section className="seccion">
      <div className="seccion-titulo">
        <h2>{titulo}</h2>
        {accion}
      </div>
      {children}
    </section>
  )
}

export function Cifras({ items }: { items: { rotulo: string; valor: ReactNode; detalle?: ReactNode }[] }) {
  return (
    <dl className="cifras">
      {items.map((i) => (
        <div key={i.rotulo}>
          <dt>{i.rotulo}</dt>
          <dd>{i.valor}</dd>
          {i.detalle && <dd className="detalle">{i.detalle}</dd>}
        </div>
      ))}
    </dl>
  )
}

/** `largo`: columna de texto que puede ocupar varias líneas (las demás no se parten). */
export interface Columna<F = any> { titulo: string; ver: (f: F) => ReactNode; num?: boolean; largo?: boolean }

export function Tabla<F = any>({ columnas, filas, clave, vacio = 'No hay datos para mostrar.', alta }: {
  columnas: Columna<F>[]; filas: F[]; clave: (f: F, i: number) => string | number; vacio?: string; alta?: boolean
}) {
  if (!filas.length) return <p className="vacio">{vacio}</p>
  return (
    <div className={'tabla' + (alta ? ' tabla-alta' : '')}>
      <table>
        <thead>
          <tr>{columnas.map((c) => <th key={c.titulo} className={c.num ? 'num' : ''}>{c.titulo}</th>)}</tr>
        </thead>
        <tbody>
          {filas.map((f, i) => (
            <tr key={clave(f, i)}>{columnas.map((c) => <td key={c.titulo} className={c.num ? 'num' : c.largo ? 'largo' : ''}>{c.ver(f)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export const Marca = ({ tono, children }: { tono: Nivel | 'neutro'; children: ReactNode }) => (
  <span className={`marca marca-${tono}`}>{children}</span>
)
export const Riesgo = ({ nivel }: { nivel: Nivel }) => <Marca tono={nivel}>{NIVELES[nivel]}</Marca>

export function Medidor({ valor, nivel }: { valor: number; nivel: Nivel }) {
  return (
    <span className="medidor">
      <span><i className={`fondo-${nivel}`} style={{ width: `${Math.min(valor, 1) * 100}%` }} /></span>
      {num(valor * 100, 1)} %
    </span>
  )
}

export function Boton({ ocupado, tipo = 'secundario', children, disabled, className = '', ...resto }:
  ButtonHTMLAttributes<HTMLButtonElement> & { ocupado?: boolean; tipo?: 'principal' | 'secundario' }) {
  return (
    <button type="button" {...resto} className={`boton boton-${tipo} ${className}`} disabled={disabled || ocupado}>
      {ocupado && <LoaderCircle size={15} className="gira" />}
      {children}
    </button>
  )
}

export function Campo({ rotulo, ayuda, children }: { rotulo: string; ayuda?: string; children: ReactNode }) {
  return (
    <label className="campo">
      <span>{rotulo}</span>
      {children}
      {ayuda && <small>{ayuda}</small>}
    </label>
  )
}

export function Casilla({ valor, cambiar, children }: { valor: boolean; cambiar: (v: boolean) => void; children: ReactNode }) {
  return (
    <label className="casilla">
      <input type="checkbox" checked={valor} onChange={(e) => cambiar(e.target.checked)} />
      <span>{children}</span>
    </label>
  )
}

export function Selector<T extends string>({ opciones, valor, cambiar, nombre }: {
  opciones: { valor: T; texto: string }[]; valor: T; cambiar: (v: T) => void; nombre: string
}) {
  return (
    <div className="selector" role="group" aria-label={nombre}>
      {opciones.map((o) => (
        <button type="button" key={o.valor} aria-pressed={o.valor === valor} onClick={() => cambiar(o.valor)}>{o.texto}</button>
      ))}
    </div>
  )
}

export const Aviso = ({ tono = 'info', children }: { tono?: 'info' | 'error' | 'ok' | 'alerta'; children: ReactNode }) => (
  <div className={`aviso aviso-${tono}`} role={tono === 'error' ? 'alert' : 'status'}>{children}</div>
)
export const Nota = ({ children }: { children: ReactNode }) => <p className="nota">{children}</p>
export const Esqueleto = () => <div className="esqueleto" aria-label="Cargando"><div /><div /><div /></div>

/** Estado de carga y error de una consulta; muestra el contenido en cuanto hay datos. */
export function Contenido({ q, children }: { q: { datos?: any; error: string }; children: (d: any) => ReactNode }) {
  if (q.datos === undefined) return q.error ? <Aviso tono="error">{q.error}</Aviso> : <Esqueleto />
  return <>{q.error && <Aviso tono="alerta">No se pudo actualizar: {q.error}</Aviso>}{children(q.datos)}</>
}

export function Barras({ datos, formato = (v: number) => num(v) }: {
  datos: { rotulo: string; valor: number; color?: string; destacado?: boolean }[]; formato?: (v: number) => string
}) {
  const tope = Math.max(...datos.map((d) => d.valor), 1e-9)
  return (
    <ul className="barras">
      {datos.map((d) => (
        <li key={d.rotulo} className={d.destacado ? 'destacado' : ''}>
          <span>{d.rotulo}</span>
          <span className="pista"><i style={{ width: `${(d.valor / tope) * 100}%`, background: d.color }} /></span>
          <b>{formato(d.valor)}</b>
        </li>
      ))}
    </ul>
  )
}

// ------------------------------------------------------------------ avisos emergentes
type Emergente = { id: number; texto: string; error: boolean }
const Avisar = createContext<(texto: string, error?: boolean) => void>(() => {})
export const useAvisar = () => useContext(Avisar)

export function Emergentes({ children }: { children: ReactNode }) {
  const [lista, setLista] = useState<Emergente[]>([])
  const avisar = useCallback((texto: string, error = false) => {
    const id = Date.now() + Math.random()
    setLista((l) => [...l.slice(-3), { id, texto, error }])
    setTimeout(() => setLista((l) => l.filter((x) => x.id !== id)), error ? 9000 : 5000)
  }, [])
  return (
    <Avisar.Provider value={avisar}>
      {children}
      <div className="emergentes" aria-live="polite">
        {lista.map((e) => <div key={e.id} className={e.error ? 'error' : ''}>{e.texto}</div>)}
      </div>
    </Avisar.Provider>
  )
}

/** Ejecuta una acción mostrando el estado "ocupado" y avisando si falla. */
export function useAccion() {
  const [ocupado, setOcupado] = useState(false)
  const avisar = useAvisar()
  const ejecutar = useCallback(async (f: () => Promise<void>) => {
    setOcupado(true)
    try { await f() } catch (e) { avisar((e as Error).message, true) } finally { setOcupado(false) }
  }, [avisar])
  return [ocupado, ejecutar] as const
}
