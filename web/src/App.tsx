import { useEffect, useState, type ComponentType, type FormEvent } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import {
  ArrowLeftRight, CalendarCheck, CalendarPlus, ChartLine, LogOut, Menu, MessagesSquare, NotebookText, Users, X, type LucideIcon,
} from 'lucide-react'
import { api, invalidar, SESION_VENCIDA, useApi } from './api'
import { Aviso, Boton, Campo, Emergentes } from './ui'
import { ProveedorLlamada } from './Llamada'
import Hoy from './pages/Hoy'
import Pacientes from './pages/Pacientes'
import NuevaCita from './pages/NuevaCita'
import Citas from './pages/Citas'
import Espera from './pages/Espera'
import Contactos from './pages/Contactos'
import Modelo from './pages/Modelo'

// Una pantalla por tarea del personal de admisión y citas, en el orden en que se usan.
const PAGINAS: { ruta: string; titulo: string; icono: LucideIcon; vista: ComponentType }[] = [
  { ruta: '/', titulo: 'Hoy', icono: CalendarCheck, vista: Hoy },
  { ruta: '/pacientes', titulo: 'Pacientes', icono: Users, vista: Pacientes },
  { ruta: '/nueva-cita', titulo: 'Nueva cita', icono: CalendarPlus, vista: NuevaCita },
  { ruta: '/citas', titulo: 'Citas', icono: NotebookText, vista: Citas },
  { ruta: '/espera', titulo: 'Lista de espera', icono: ArrowLeftRight, vista: Espera },
  { ruta: '/contactos', titulo: 'Contactos realizados', icono: MessagesSquare, vista: Contactos },
  { ruta: '/modelo', titulo: 'El modelo', icono: ChartLine, vista: Modelo },
]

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
  const { pathname, search } = useLocation()
  useEffect(() => {
    setAbierto(false)
    window.scrollTo(0, 0)
    document.title = `${PAGINAS.find((p) => p.ruta === pathname)?.titulo ?? 'Hoy'} | Gestión de Inasistencias`
  }, [pathname])
  const automaticos = estado && !estado.manual && estado.bot_activo
  return (
    <div className="marco">
      <aside className={abierto ? 'lateral abierto' : 'lateral'}>
        <div className="marca-sistema">
          <img src="/logo.svg" alt="" width={34} height={34} />
          <div><b>Gestión de Inasistencias</b><span>{estado?.establecimiento ?? 'Consulta externa'}</span></div>
          <button type="button" className="boton-menu" onClick={() => setAbierto(!abierto)} aria-expanded={abierto} aria-label="Menú">
            {abierto ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
        <nav>
          {PAGINAS.map((p) => (
            <NavLink key={p.ruta} to={p.ruta} end><p.icono size={18} aria-hidden />{p.titulo}</NavLink>
          ))}
        </nav>
        <footer>
          {estado ? (
            <>
              <span><i className={automaticos ? 'punto activo' : 'punto'} />
                {estado.manual ? 'Contactos a mano' : automaticos ? 'Avisos automáticos activos' : 'Avisos automáticos detenidos'}</span>
              <span><i className={estado.canales.twilio ? 'punto activo' : 'punto'} />Llamadas desde la web {estado.canales.twilio ? 'disponibles' : 'no configuradas'}</span>
              <span><i className={estado.canales.telegram ? 'punto activo' : 'punto'} />Telegram {estado.canales.telegram ? 'conectado' : 'no configurado'}</span>
              {estado.base_temporal && <span>Demostración: los datos se borran si el servidor se reinicia.</span>}
            </>
          ) : <span>Conectando…</span>}
          {conClave && <button type="button" onClick={salir}><LogOut size={15} /> Cerrar sesión</button>}
        </footer>
      </aside>
      <main className="principal">
        <Routes>
          {/* la clave reinicia el formulario al pasar de una cita nueva a reprogramar otra */}
          {PAGINAS.map((p) => <Route key={p.ruta} path={p.ruta} element={<p.vista key={p.ruta === '/nueva-cita' ? search : p.ruta} />} />)}
          <Route path="*" element={<Hoy />} />
        </Routes>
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
      <ProveedorLlamada>
        <Sistema conClave={sesion.requiere}
          salir={async () => { await api('/sesion', { metodo: 'DELETE' }).catch(() => {}); invalidar(); revisar() }} />
      </ProveedorLlamada>
    </Emergentes>
  )
}
