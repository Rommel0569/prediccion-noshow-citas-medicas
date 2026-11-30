import { useState, type ChangeEvent } from 'react'
import { Download } from 'lucide-react'
import { api } from '../api'
import { Aviso, Boton, Campo, Encabezado, Nota, Seccion, Tabla, useAccion, useAvisar } from '../ui'
import { num, pct } from '../formato'

const OPCIONES = [
  ['Sin datos locales', 'Usar el modelo base', 'Ordena bien el riesgo; los porcentajes son aproximados.'],
  ['Al menos 200 citas con resultado de asistencia', 'Recalibrar', 'Ajusta las probabilidades y los umbrales al establecimiento.'],
  ['Un año o más de historial', 'Reentrenar', 'Aprende de los datos locales e incorpora especialidad y turno.'],
]
const COLUMNAS = [
  ['id_paciente', 'Sí', 'Documento o N.° de historia anonimizado; permite calcular inasistencias previas'],
  ['fecha_registro', 'Sí', 'Día en que se otorgó la cita'],
  ['fecha_cita', 'Sí', 'Día de la consulta'],
  ['edad', 'Sí', 'Años'],
  ['zona', 'Sí', 'Distrito, comuna o localidad de residencia del paciente'],
  ['falto', 'Para entrenar o recalibrar', '1 si no asistió, 0 si asistió'],
  ['subsidio', 'Recomendada', '1 si tiene SIS, FONASA A-B u otro régimen subsidiado'],
  ['hipertension, diabetes', 'Opcional', 'Derivadas de diagnósticos CIE-10'],
  ['canal_disponible', 'Recomendada', 'whatsapp, sms_voz o ninguno; si falta se simula'],
  ['servicio', 'Recomendada', 'Especialidad: entra al modelo al reentrenar y limita la reasignación'],
  ['turno', 'Recomendada', 'Mañana o tarde: entra al modelo al reentrenar'],
  ['sexo, faltas_previas', 'Opcional', 'El sexo no entra al modelo; las faltas previas se calculan si no vienen'],
]

export default function Establecimientos() {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [revision, setRevision] = useState<any>(null)
  const [modelo, setModelo] = useState<{ url: string; detalle: any } | null>(null)
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()

  const elegir = (e: ChangeEvent<HTMLInputElement>) => {
    const a = e.target.files?.[0] ?? null
    setArchivo(a); setRevision(null); setModelo(null)
    if (a) ejecutar(async () => setRevision(await api('/recalibrar/verificar', { csv: a })))
  }
  const recalibrar = () => ejecutar(async () => {
    const r = await api('/recalibrar', { csv: archivo! })
    const bytes = Uint8Array.from(atob(r.modelo), (c) => c.charCodeAt(0))
    setModelo({ url: URL.createObjectURL(new Blob([bytes])), detalle: r.detalle })
    avisar('Modelo recalibrado.')
  })

  return (
    <>
      <Encabezado titulo="Incorporar un establecimiento" descripcion="Aplicación del sistema en un hospital distinto al de entrenamiento" />
      <Tabla filas={OPCIONES} clave={(f) => f[0]} columnas={[
        { titulo: 'Situación', largo: true, ver: (f) => f[0] }, { titulo: 'Acción', ver: (f) => <b>{f[1]}</b> }, { titulo: 'Efecto', largo: true, ver: (f) => f[2] },
      ]} />
      <Seccion titulo="Paso 1. Preparar los datos" accion={
        <div className="fila-acciones">
          <a className="boton boton-secundario" href="/api/plantillas/datos" download><Download size={15} />Plantilla de datos (CSV)</a>
          <a className="boton boton-secundario" href="/api/plantillas/configuracion" download><Download size={15} />Plantilla de configuración (YAML)</a>
        </div>
      }>
        <p style={{ marginBottom: 10 }}>Exportar el historial de citas a CSV, una fila por cita, con el identificador del paciente anonimizado (nunca nombres, DNI ni teléfonos).</p>
        <Tabla filas={COLUMNAS} clave={(f) => f[0]} columnas={[
          { titulo: 'Columna', ver: (f) => <code>{f[0]}</code> }, { titulo: 'Obligatoria', ver: (f) => f[1] }, { titulo: 'Descripción', largo: true, ver: (f) => f[2] },
        ]} />
      </Seccion>
      <Seccion titulo="Paso 2. Configurar el establecimiento">
        <p>Copiar la plantilla de configuración como <code>config/mi_hospital.yaml</code> y completar los nombres de las columnas locales, los textos que indican inasistencia, los costos de cada canal y el porcentaje de citas que el personal puede llamar.</p>
      </Seccion>
      <Seccion titulo="Paso 3. Verificar y recalibrar">
        <div className="caja pila">
          <Campo rotulo="Historial local en formato estándar, con la columna falto (CSV, máximo 5 MB)">
            <input type="file" accept=".csv,text/csv" onChange={elegir} disabled={ocupado} />
          </Campo>
          {revision && <Aviso tono="ok">Archivo válido: {num(revision.filas_finales)} citas; inasistencia local {pct(revision.tasa_inasistencia)}.</Aviso>}
          {revision && !revision.suficiente && <Aviso tono="alerta">Se necesitan al menos 200 citas con asistencias e inasistencias para recalibrar.</Aviso>}
          {revision?.suficiente && <div><Boton tipo="principal" ocupado={ocupado} onClick={recalibrar}>Recalibrar con estos datos</Boton></div>}
          {modelo && (
            <>
              <p>Recalibrado con {num(modelo.detalle.citas)} citas; AUC local {num(modelo.detalle.auc_local, 3)}. El modelo en uso no cambia.</p>
              <div><a className="boton boton-secundario" href={modelo.url} download="sistema_recalibrado.joblib"><Download size={15} />Descargar modelo recalibrado</a></div>
            </>
          )}
        </div>
        <Nota>También por consola: <code>python recalibrar.py --config config/mi_hospital.yaml --salida modelos/mi_hospital.joblib</code> para recalibrar, o <code>python entrenar.py --config config/mi_hospital.yaml</code> para reentrenar.</Nota>
      </Seccion>
    </>
  )
}
