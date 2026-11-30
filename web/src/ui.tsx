import { createContext, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { LoaderCircle, X } from 'lucide-react'
import { NIVELES, pct, type Nivel } from './formato'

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
export interface Columna<F = any> { titulo: string; ver: (f: F) => ReactNode; largo?: boolean; acciones?: boolean }

export function Tabla<F = any>({ columnas, filas, clave, vacio = 'No hay datos para mostrar.', alta }: {
  columnas: Columna<F>[]; filas: F[]; clave: (f: F) => string | number; vacio?: ReactNode; alta?: boolean
}) {
  if (!filas.length) return <p className="vacio">{vacio}</p>
  const clase = (c: Columna<F>) => (c.acciones ? 'acciones' : c.largo ? 'largo' : undefined)
  return (
    <div className={'tabla' + (alta ? ' tabla-alta' : '')}>
      <table>
        <thead>
          <tr>{columnas.map((c) => <th key={c.titulo} className={clase(c)}>{c.titulo}</th>)}</tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={clave(f)}>
              {columnas.map((c) => <td key={c.titulo} className={clase(c)} data-titulo={c.titulo}>{c.ver(f)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export const Marca = ({ tono, children }: { tono: Nivel | 'neutro'; children: ReactNode }) => (
  <span className={`marca marca-${tono}`}>{children}</span>
)

/** Riesgo de inasistencia: nivel y probabilidad juntos, para priorizar a quién llamar. */
export const Riesgo = ({ nivel, valor }: { nivel?: Nivel | null; valor?: number | null }) =>
  nivel ? <Marca tono={nivel}>{NIVELES[nivel]} {pct(valor)}</Marca> : <span className="suave">—</span>

export function Boton({ ocupado, tipo = 'secundario', chico, children, disabled, className = '', ...resto }:
  ButtonHTMLAttributes<HTMLButtonElement> & { ocupado?: boolean; tipo?: 'principal' | 'secundario' | 'peligro'; chico?: boolean }) {
  return (
    <button type="button" {...resto} className={`boton boton-${tipo}${chico ? ' chico' : ''} ${className}`} disabled={disabled || ocupado}>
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

/** Campo para elegir un paciente registrado: se escribe el N.° de historia y se sugieren los existentes. */
export function ElegirPaciente({ valor, cambiar, pacientes }: { valor: string; cambiar: (v: string) => void; pacientes: any[] }) {
  return (
    <Campo rotulo="N.° de historia del paciente">
      <input list="lista-pacientes" required maxLength={40} autoComplete="off" value={valor}
        onChange={(e) => cambiar(e.target.value)} placeholder="Escriba para buscar" />
      <datalist id="lista-pacientes">
        {pacientes.map((p) => <option key={p.id_paciente} value={p.id_paciente} />)}
      </datalist>
    </Campo>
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

export function Dialogo({ titulo, cerrar, children }: { titulo: string; cerrar: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { if (!ref.current?.open) ref.current?.showModal() }, [])
  return (
    <dialog ref={ref} className="dialogo" aria-label={titulo} onCancel={(e) => { e.preventDefault(); cerrar() }}>
      <div className="dialogo-titulo">
        <h2>{titulo}</h2>
        <button type="button" onClick={cerrar} aria-label="Cerrar"><X size={20} /></button>
      </div>
      {children}
    </dialog>
  )
}

// ------------------------------------------------------------------ confirmaciones y avisos emergentes
type Pregunta = { titulo: string; texto: string; aceptar: string; peligro?: boolean }
const Confirmar = createContext<(p: Pregunta) => Promise<boolean>>(async () => false)
export const useConfirmar = () => useContext(Confirmar)

type Emergente = { id: number; texto: string; error: boolean }
const Avisar = createContext<(texto: string, error?: boolean) => void>(() => {})
export const useAvisar = () => useContext(Avisar)

export function Emergentes({ children }: { children: ReactNode }) {
  const [lista, setLista] = useState<Emergente[]>([])
  const [pregunta, setPregunta] = useState<(Pregunta & { resolver: (v: boolean) => void }) | null>(null)
  const avisar = useCallback((texto: string, error = false) => {
    const id = Date.now() + Math.random()
    setLista((l) => [...l.slice(-3), { id, texto, error }])
    setTimeout(() => setLista((l) => l.filter((x) => x.id !== id)), error ? 9000 : 5000)
  }, [])
  const confirmar = useCallback((p: Pregunta) => new Promise<boolean>((resolver) => setPregunta({ ...p, resolver })), [])
  const responder = (v: boolean) => { pregunta?.resolver(v); setPregunta(null) }
  return (
    <Avisar.Provider value={avisar}>
      <Confirmar.Provider value={confirmar}>
        {children}
        {pregunta && (
          <Dialogo titulo={pregunta.titulo} cerrar={() => responder(false)}>
            <p>{pregunta.texto}</p>
            <div className="dialogo-pie">
              <Boton onClick={() => responder(false)}>Volver</Boton>
              <Boton tipo={pregunta.peligro ? 'peligro' : 'principal'} onClick={() => responder(true)}>{pregunta.aceptar}</Boton>
            </div>
          </Dialogo>
        )}
        <div className="emergentes" aria-live="polite">
          {lista.map((e) => <div key={e.id} className={e.error ? 'error' : ''}>{e.texto}</div>)}
        </div>
      </Confirmar.Provider>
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
