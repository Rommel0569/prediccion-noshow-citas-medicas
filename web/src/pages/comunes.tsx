import { Link } from 'react-router-dom'
import { useApi } from '../api'
import { useFuente } from '../fuente'
import { Aviso, Medidor, Riesgo, Selector, type Columna } from '../ui'
import { ACCIONES, CANAL_DISPONIBLE, num, type Nivel } from '../formato'

export interface FilaAgenda {
  id_cita: string; fecha_cita: string; edad: number; dias_anticipacion: number; faltas_previas: number; probabilidad: number
  nivel: Nivel; canal_accion: string; canal_disponible: string; momento: string; costo: number
}

export const COLUMNAS_AGENDA: Columna<FilaAgenda>[] = [
  { titulo: 'N.° de cita', ver: (f) => f.id_cita },
  { titulo: 'Fecha de cita', ver: (f) => f.fecha_cita },
  { titulo: 'Edad', ver: (f) => f.edad, num: true },
  { titulo: 'Anticipación (días)', ver: (f) => f.dias_anticipacion, num: true },
  { titulo: 'Inasistencias previas', ver: (f) => f.faltas_previas, num: true },
  { titulo: 'Riesgo', ver: (f) => <Medidor valor={f.probabilidad} nivel={f.nivel} /> },
  { titulo: 'Nivel', ver: (f) => <Riesgo nivel={f.nivel} /> },
  { titulo: 'Acción asignada', ver: (f) => ACCIONES[f.canal_accion] },
  { titulo: 'Canal disponible', ver: (f) => CANAL_DISPONIBLE[f.canal_disponible] },
  { titulo: 'Momento del contacto', largo: true, ver: (f) => f.momento },
  { titulo: 'Costo (S/)', ver: (f) => num(f.costo, 2), num: true },
]

/** Elegir entre las citas registradas y la agenda de demostración (no disponible en la nube). */
export function ElegirFuente({ actual }: { actual?: string }) {
  const [, cambiar] = useFuente()
  const { datos: estado } = useApi('/estado')
  if (!actual || !estado || estado.en_nube) return null
  const archivo = actual.startsWith('archivo:')
  return (
    <Selector nombre="Origen de la agenda" valor={archivo ? 'archivo' : actual}
      cambiar={(v) => { if (v !== 'archivo') cambiar(v) }}
      opciones={[
        { valor: 'registradas', texto: 'Citas registradas' },
        { valor: 'demo', texto: 'Demostración' },
        ...(archivo ? [{ valor: 'archivo', texto: 'Archivo cargado' }] : []),
      ]} />
  )
}

export const SinCitas = () => (
  <Aviso>
    Todavía no hay citas registradas. Registre pacientes en <Link to="/admision">Admisión de pacientes</Link> y agende sus citas
    en <Link to="/programar">Programación de citas</Link>.
  </Aviso>
)
