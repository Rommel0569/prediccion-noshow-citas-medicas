import { lazy, Suspense, useEffect, useState, type ComponentType, type FormEvent } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import {
  Activity, ArrowLeftRight, Building2, CalendarPlus, ClipboardCheck, ContactRound, LayoutDashboard, LogOut, Menu, MessagesSquare,
  NotebookText, RadioTower, SlidersHorizontal, UserPlus, X, type LucideIcon,
} from 'lucide-react'
import { api, invalidar, SESION_VENCIDA, useApi } from './api'
import { ProveedorFuente } from './fuente'
import { Aviso, Boton, Campo, Emergentes, Esqueleto } from './ui'
import Panel from './pages/Panel'
import Admision from './pages/Admision'
import Programar from './pages/Programar'
import Citas from './pages/Citas'
import Agenda from './pages/Agenda'
import Registro from './pages/Registro'
import Cupos from './pages/Cupos'

const Indicadores = lazy(() => import('./pages/Indicadores'))
const Modelo = lazy(() => import('./pages/Modelo'))
const Canales = lazy(() => import('./pages/Canales'))
const Configuracion = lazy(() => import('./pages/Configuracion'))
const Establecimientos = lazy(() => import('./pages/Establecimientos'))

type Pagina = { ruta: string; titulo: string; icono: LucideIcon; vista: ComponentType }
const MENU: { grupo: string; paginas: Pagina[] }[] = [
  { grupo: 'Operación', paginas: [
    { ruta: '/', titulo: 'Panel de control', icono: LayoutDashboard, vista: Panel },
    { ruta: '/admision', titulo: 'Admisión de pacientes', icono: UserPlus, vista: Admision },
    { ruta: '/programar', titulo: 'Programación de citas', icono: CalendarPlus, vista: Programar },
    { ruta: '/citas', titulo: 'Citas registradas', icono: NotebookText, vista: Citas },
    { ruta: '/contactos', titulo: 'Agenda y contactos', icono: ContactRound, vista: Agenda },
    { ruta: '/registro', titulo: 'Registro de contactos', icono: MessagesSquare, vista: Registro },
    { ruta: '/cupos', titulo: 'Confirmaciones y cupos', icono: ArrowLeftRight, vista: Cupos },
  ] },
  { grupo: 'Análisis', paginas: [
    { ruta: '/indicadores', titulo: 'Indicadores de gestión', icono: Activity, vista: Indicadores },
    { ruta: '/calidad_modelo', titulo: 'Calidad del modelo', icono: ClipboardCheck, vista: Modelo },
  ] },
  { grupo: 'Administración', paginas: [
    { ruta: '/canales', titulo: 'Canales de contacto', icono: RadioTower, vista: Canales },
    { ruta: '/configuracion', titulo: 'Configuración', icono: SlidersHorizontal, vista: Configuracion },
    { ruta: '/establecimientos', titulo: 'Incorporar establecimiento', icono: Building2, vista: Establecimientos },
  ] },
]
const PAGINAS = MENU.flatMap((g) => g.paginas)

function Acceso({ entrar }: { entrar: () => void }) {
  const [clave, setClave] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  async function enviar(e: FormEvent) {
    e.preventDefault()
    setOcupado(true); setError('')
    try { await api('/sesion', { cuerpo: { clave } }); entrar() }
    catch (x) { setError((x as Error).message) }
    finally { setOcupado(false) }
  }
  return (
    <main className="acceso">
      <form onSubmit={enviar}>
        <img src="/logo.svg" alt="" width={44} height={44} />
        <h1>Gestión de Inasistencias</h1>
        <p>Acceso restringido al personal del establecimiento</p>
        <Campo rotulo="Contraseña">
          <input type="password" autoFocus autoComplete="current-password" value={clave} onChange={(e) => setClave(e.target.value)} />
        </Campo>
        {error && <Aviso tono="error">{error}</Aviso>}
        <Boton type="submit" tipo="principal" ocupado={ocupado} disabled={!clave}>Ingresar</Boton>
      </form>
    </main>
  )
}

function Sistema({ conClave, salir }: { conClave: boolean; salir: () => void }) {
  const { datos: estado } = useApi('/estado', { cada: 30000 })
  const [abierto, setAbierto] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => {
    setAbierto(false)
    window.scrollTo(0, 0)
    document.title = `${PAGINAS.find((p) => p.ruta === pathname)?.titulo ?? 'Inicio'} | Gestión de Inasistencias`
  }, [pathname])
  const canales = estado ? [estado.canales.telegram && 'Telegram', estado.canales.twilio && 'Twilio'].filter(Boolean).join(', ') : ''
  return (
    <div className="marco">
      <aside className={abierto ? 'lateral abierto' : 'lateral'}>
        <div className="marca-sistema">
          <img src="/logo.svg" alt="" width={34} height={34} />
          <div><b>Gestión de Inasistencias</b><span>{estado?.establecimiento ?? 'Consulta externa'}</span></div>
          <button type="button" className="boton-menu" onClick={() => setAbierto(!abierto)} aria-expanded={abierto} aria-label="Menú">
            {abierto ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
        <nav>
          {MENU.map((g) => (
            <div key={g.grupo}>
              <h2>{g.grupo}</h2>
              {g.paginas.map((p) => (
                <NavLink key={p.ruta} to={p.ruta} end><p.icono size={17} aria-hidden />{p.titulo}</NavLink>
              ))}
            </div>
          ))}
        </nav>
        <footer>
          {estado ? (
            <>
              <span>Modelo: {estado.modelo} (AUC {estado.auc.toFixed(3).replace('.', ',')})</span>
              <span>Canales: {canales || 'sin configurar'}</span>
              <span><i className={estado.bot_activo ? 'punto activo' : 'punto'} />Servicio del bot {estado.bot_activo ? 'activo' : 'detenido'}</span>
            </>
          ) : <span>Conectando…</span>}
          {conClave && <button type="button" onClick={salir}><LogOut size={15} /> Cerrar sesión</button>}
        </footer>
      </aside>
      <main className="principal">
        <Suspense fallback={<Esqueleto />}>
          <Routes>
            {PAGINAS.map((p) => <Route key={p.ruta} path={p.ruta} element={<p.vista />} />)}
            <Route path="*" element={<Panel />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  )
}

export default function App() {
  const [sesion, setSesion] = useState<{ requiere: boolean; autenticado: boolean }>()
  const [error, setError] = useState('')
  const revisar = () => api('/sesion').then((s) => { setSesion(s); setError('') }).catch((e) => setError(e.message))
  useEffect(() => {
    revisar()
    const vencida = () => setSesion({ requiere: true, autenticado: false })
    window.addEventListener(SESION_VENCIDA, vencida)
    return () => window.removeEventListener(SESION_VENCIDA, vencida)
  }, [])

  if (!sesion) {
    return (
      <main className="acceso">
        <form onSubmit={(e) => { e.preventDefault(); revisar() }}>
          {error ? <><Aviso tono="error">{error}</Aviso><Boton type="submit">Reintentar</Boton></> : <p>Conectando con el servidor…</p>}
        </form>
      </main>
    )
  }
  if (!sesion.autenticado) return <Acceso entrar={() => { invalidar(); revisar() }} />
  return (
    <Emergentes>
      <ProveedorFuente>
        <Sistema conClave={sesion.requiere}
          salir={async () => { await api('/sesion', { metodo: 'DELETE' }).catch(() => {}); invalidar(); revisar() }} />
      </ProveedorFuente>
    </Emergentes>
  )
}
