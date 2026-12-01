import { useState } from 'react'
import { Download } from 'lucide-react'
import { useApi } from '../api'
import { AZUL, Barras, dec, GRIS, Lineas, NARANJA } from '../Graficos'
import { Aviso, Cifras, Contenido, Encabezado, Marca, Nota, Seccion, Selector, Tabla } from '../ui'
import { fecha, NIVELES, num, type Nivel } from '../formato'

type Vista = 'reduccion' | 'prediccion' | 'aqui'

const p1 = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${dec(v * 100, 1)} %`)
const pts = (v: number) => `${dec(v * 100, 1)} puntos`
const intervalo = (ic: number[]) => `IC 95 %: ${dec(ic[0] * 100, 1)} a ${dec(ic[1] * 100, 1)} %`

function Reduccion({ d }: { d: any }) {
  const r = d.reduccion
  const esc = Object.fromEntries(r.escenarios.map((e: any) => [e.escenario, e]))
  const orden = ['Conservador', 'Prudente', 'Referencia', 'Optimista'].map((n) => esc[n])   // del supuesto más bajo al más alto
  return (
    <>
      <Cifras items={[
        { rotulo: 'Reducción esperada, escenario prudente', valor: p1(esc.Prudente.sistema.reduccion), detalle: intervalo(esc.Prudente.sistema.ic95) },
        { rotulo: 'Reducción, escenario de referencia', valor: p1(esc.Referencia.sistema.reduccion), detalle: intervalo(esc.Referencia.sistema.ic95) },
        { rotulo: 'Solo SMS a todos (referencia)', valor: p1(esc.Referencia.sms_todos.reduccion), detalle: 'Mismo aviso para cualquier paciente' },
        { rotulo: 'Citas de prueba evaluadas', valor: num(r.citas), detalle: `${num(r.inasistencias)} inasistencias reales (${p1(r.tasa_observada)})` },
      ]} />
      <div className="seccion">
        <Aviso tono="alerta">
          Es una estimación, no un resultado garantizado: se aplica el efecto de cada canal sobre las inasistencias reales de citas que
          el modelo no vio al entrenar. Para confirmarlo en un establecimiento se necesita un piloto con grupo de control (unas{' '}
          {num(d.piloto.citas_por_grupo_para_detectar['15 %'])} citas por grupo para detectar una reducción del 15 %).
        </Aviso>
      </div>
      <Seccion titulo="Lo observado en datos reales: citas con y sin SMS">
        <Tabla filas={d.evidencia.grupos} clave={(g: any) => g.grupo} columnas={[
          { titulo: 'Riesgo según el modelo', ver: (g: any) => <b>{g.grupo === 'Todas' ? 'Todas' : `Tercio ${g.grupo.toLowerCase()}`}</b> },
          { titulo: 'Citas', ver: (g: any) => num(g.citas) },
          { titulo: 'Faltó sin SMS', ver: (g: any) => p1(g.tasa_sin) },
          { titulo: 'Faltó con SMS', ver: (g: any) => p1(g.tasa_con) },
          { titulo: 'Diferencia', ver: (g: any) => <>{pts(g.diferencia)}<small>IC 95 %: {pts(g.diferencia_ic95[0])} a {pts(g.diferencia_ic95[1])}</small></> },
          { titulo: 'Avisos por asistencia ganada', ver: (g: any) => dec(g.contactos_por_asistencia, 0) },
        ]} />
        <Nota>
          {num(d.evidencia.citas)} citas con 3 o más días de anticipación; el riesgo lo calculó un modelo entrenado solo con citas anteriores
          y las tasas están ajustadas para comparar pacientes parecidos. Es una asociación observada, no un experimento: quienes recibieron
          el SMS tenían además más inasistencias previas, así que la causa debe confirmarse con un piloto.
        </Nota>
      </Seccion>
      <Seccion titulo="Cuánto se evitaría al aplicar el sistema (simulación)">
        <div className="caja">
          <Barras titulo="Porcentaje de las inasistencias que se evita en cada escenario" formato={p1}
            series={[{ nombre: 'Sistema propuesto', color: AZUL }, { nombre: 'SMS a todos', color: NARANJA }]}
            grupos={orden.map((e: any) => ({ nombre: e.escenario, valores: [e.sistema.reduccion, e.sms_todos.reduccion] }))} />
        </div>
      </Seccion>
      <Seccion titulo="Qué se supone en cada escenario">
        <Tabla filas={orden} clave={(e: any) => e.escenario} columnas={[
          { titulo: 'Escenario', ver: (e: any) => <b>{e.escenario}</b> },
          { titulo: 'Supuestos', largo: true, ver: (e: any) => e.supuesto },
          { titulo: 'Reducción', ver: (e: any) => p1(e.sistema.reduccion) },
          { titulo: 'Inasistencia resultante', ver: (e: any) => `${p1(r.tasa_observada)} → ${p1(e.sistema.tasa)}` },
          { titulo: 'Citas recuperadas', ver: (e: any) => num(e.sistema.evitadas) },
        ]} />
      </Seccion>
    </>
  )
}

function Prediccion({ d }: { d: any }) {
  const gb = d.comparacion[d.modelo.algoritmo]
  const cap = d.capacidades.find((c: any) => c.marcadas === 0.2)
  const colores: Record<string, string> = { 'Gradient Boosting': AZUL, 'Random Forest': NARANJA, 'Regresión logística': GRIS }
  const c = d.confusion
  return (
    <>
      <Cifras items={[
        { rotulo: `AUC de ${d.modelo.algoritmo}`, valor: dec(gb.auc), detalle: `IC 95 %: ${dec(gb.auc_ic95[0])} a ${dec(gb.auc_ic95[1])}` },
        { rotulo: 'Inasistencias en el 20 % de mayor riesgo', valor: p1(cap.capturadas), detalle: `${dec(cap.veces_azar, 1)} veces más que elegir al azar` },
        { rotulo: 'AUC en periodos sucesivos', valor: dec(d.validacion_temporal.resumen[d.modelo.algoritmo].media), detalle: `${d.validacion_temporal.pliegues.length} ventanas temporales` },
        { rotulo: 'AUC en zonas no vistas', valor: dec(d.zonas_no_vistas.auc_zonas_no_vistas), detalle: `Frente a ${dec(d.zonas_no_vistas.auc_zonas_vistas)} en zonas conocidas` },
      ]} />
      <Nota>
        Entrenado con {num(d.datos.entrenamiento + d.datos.validacion)} citas y evaluado en las {num(d.datos.prueba)} más recientes
        (desde el {fecha(d.datos.inicio_prueba)}). Datos: {d.datos.nombre}.
      </Nota>
      <Seccion titulo="Comparación de algoritmos">
        <Tabla filas={Object.entries(d.comparacion)} clave={([n]: any) => n} columnas={[
          { titulo: 'Algoritmo', ver: ([n]: any) => <b>{n}{n === d.modelo.algoritmo && ' (elegido)'}</b> },
          { titulo: 'AUC', ver: ([, m]: any) => dec(m.auc) },
          { titulo: 'PR-AUC', ver: ([, m]: any) => dec(m.pr_auc) },
          { titulo: 'Captadas en el 20 %', ver: ([, m]: any) => p1(m.captura_20) },
          { titulo: 'Entrenamiento', ver: ([, m]: any) => `${dec(m.segundos_entrenamiento, 1)} s` },
        ]} />
      </Seccion>
      <Seccion titulo="Curvas del modelo">
        <div className="dos-columnas">
          <div className="caja">
            <Lineas titulo="Curva ROC" ejeX="Falsos positivos" ejeY="Verdaderos positivos" series={[
              ...Object.keys(colores).map((n) => ({ nombre: `${n} (${dec(d.comparacion[n].auc)})`, color: colores[n], discontinua: n !== d.modelo.algoritmo,
                puntos: d.roc[n].x.map((v: number, i: number) => [v, d.roc[n].y[i]] as [number, number]) })),
            ]} />
          </div>
          <div className="caja">
            <Lineas titulo="Cuántas inasistencias se captan según cuántas citas se marcan" ejeX="Citas marcadas" ejeY="Inasistencias captadas"
              formato={(v) => `${Math.round(v * 100)} %`} series={[
                { nombre: 'Modelo', color: AZUL, puntos: d.ganancia.map((g: any) => [g.fraccion, g.modelo]) },
                { nombre: 'Regla: más días de espera', color: NARANJA, discontinua: true, puntos: d.ganancia.map((g: any) => [g.fraccion, g.regla]) },
                { nombre: 'Al azar', color: GRIS, discontinua: true, puntos: [[0, 0], [1, 1]] },
              ]} />
          </div>
          <div className="caja">
            <Lineas titulo="Calibración: probabilidad estimada frente a lo observado" ejeX="Probabilidad estimada" ejeY="Inasistencia observada"
              maxX={0.6} maxY={0.6} series={[
                { nombre: `Modelo calibrado (Brier ${dec(d.calibracion.calibrado.brier)})`, color: AZUL,
                  puntos: d.calibracion.calibrado.tramos.map((t: any) => [t.predicha, t.observada]) },
                { nombre: 'Coincidencia perfecta', color: GRIS, discontinua: true, puntos: [[0, 0], [0.6, 0.6]] },
              ]} />
          </div>
          <div className="caja">
            <Barras titulo="Cuánto baja el AUC si se quita cada variable" series={[{ nombre: 'Caída del AUC', color: AZUL }]}
              formato={(v) => dec(v, 4)} grupos={d.ablacion.sin_variable.map((v: any) => ({ nombre: v.nombre, valores: [v.caida] }))} />
          </div>
        </div>
      </Seccion>
      <div className="dos-columnas">
        <Seccion titulo="Aciertos con el umbral de riesgo alto">
          <Tabla filas={[
            { real: 'Faltó', si: c.vp, no: c.fn }, { real: 'Asistió', si: c.fp, no: c.vn },
          ]} clave={(f: any) => f.real} columnas={[
            { titulo: 'Lo que ocurrió', ver: (f: any) => <b>{f.real}</b> },
            { titulo: 'Marcada de riesgo alto', ver: (f: any) => num(f.si) },
            { titulo: 'No marcada', ver: (f: any) => num(f.no) },
          ]} />
          <Nota>
            Marca el {p1(c.marcadas)} de las citas. Precisión {p1(c.precision)} (de las marcadas, cuántas faltaron), sensibilidad{' '}
            {p1(c.recall)} (de las que faltaron, cuántas se marcaron) y especificidad {p1(c.especificidad)}.
          </Nota>
        </Seccion>
        <Seccion titulo="Validación en periodos sucesivos">
          <Tabla filas={d.validacion_temporal.pliegues} clave={(f: any) => f.pliegue} columnas={[
            { titulo: 'Periodo evaluado', ver: (f: any) => `${fecha(f.desde)} a ${fecha(f.hasta)}` },
            { titulo: 'Citas', ver: (f: any) => num(f.prueba) },
            { titulo: 'AUC', ver: (f: any) => dec(f.auc[d.modelo.algoritmo]) },
          ]} />
          <Nota>En cada fila el modelo se entrena solo con las citas anteriores al periodo.</Nota>
        </Seccion>
      </div>
      <Seccion titulo="Desempeño por grupo de pacientes">
        <Tabla filas={d.equidad} clave={(f: any) => f.dimension + f.grupo} columnas={[
          { titulo: 'Grupo', ver: (f: any) => <><b>{f.grupo}</b><small>{f.dimension}</small></> },
          { titulo: 'Citas', ver: (f: any) => num(f.citas) },
          { titulo: 'Inasistencia', ver: (f: any) => p1(f.inasistencia) },
          { titulo: 'Estimada', ver: (f: any) => p1(f.riesgo_medio) },
          { titulo: 'AUC', ver: (f: any) => dec(f.auc) },
          { titulo: 'Marcadas alto', ver: (f: any) => p1(f.marcadas_alto) },
        ]} />
        <Nota>
          Los adultos mayores y los pacientes crónicos faltan menos y casi no llegan a riesgo alto: conviene revisar su atención con
          reglas propias (por ejemplo, llamada a quien no usa mensajería) en lugar de depender solo del umbral.
        </Nota>
      </Seccion>
    </>
  )
}

function Aqui() {
  const q = useApi('/modelo/seguimiento', { cada: 15000 })
  return (
    <Contenido q={q}>{(s) => (
      <>
        <Cifras items={[
          { rotulo: 'Citas con predicción guardada', valor: num(s.predicciones) },
          { rotulo: 'Aún por ocurrir', valor: num(s.pendientes) },
          { rotulo: 'Con asistencia registrada', valor: num(s.cerradas), detalle: `${num(s.inasistencias)} inasistencias` },
          { rotulo: 'Inasistencia observada', valor: p1(s.observada), detalle: `Estimada por el modelo: ${p1(s.estimada)}` },
        ]} />
        <Seccion titulo="Predicción frente a lo que ocurrió">
          {s.cerradas ? (
            <>
              <Tabla filas={s.por_nivel} clave={(f: any) => f.nivel} columnas={[
                { titulo: 'Riesgo al dar la cita', ver: (f: any) => <Marca tono={f.nivel}>{NIVELES[f.nivel as Nivel]}</Marca> },
                { titulo: 'Citas', ver: (f: any) => num(f.citas) },
                { titulo: 'Faltaron', ver: (f: any) => num(f.inasistencias) },
                { titulo: 'Observada', ver: (f: any) => p1(f.observada) },
                { titulo: 'Estimada', ver: (f: any) => p1(f.estimada) },
              ]} />
              <Nota>
                {s.auc !== null ? `AUC con las citas del establecimiento: ${dec(s.auc)}. ` : `El AUC se calcula a partir de ${s.minimo_auc} citas con resultado. `}
                Si el sistema logra que los pacientes asistan, lo observado en riesgo alto quedará por debajo de lo estimado.
              </Nota>
            </>
          ) : (
            <p className="vacio">Todavía no hay citas con resultado. Marque en Citas si el paciente asistió o no, y aquí se comparará con lo que estimó el modelo.</p>
          )}
        </Seccion>
        <Seccion titulo="Adaptar el modelo a este establecimiento">
          <div className="caja pila">
            <p>
              El historial registrado ({num(s.historial)} citas con resultado) se descarga en el formato que usa el entrenamiento. Con
              unos cientos de citas se pueden ajustar los porcentajes (recalibrar); para reentrenar el modelo con datos propios hacen
              falta varios miles.
            </p>
            <div className="fila-acciones">
              <a className="boton boton-secundario" href="/api/modelo/historial.csv" download><Download size={15} />Descargar historial (CSV)</a>
            </div>
          </div>
        </Seccion>
      </>
    )}</Contenido>
  )
}

export default function Modelo() {
  const q = useApi('/modelo')
  const [vista, setVista] = useState<Vista>('reduccion')
  return (
    <>
      <Encabezado titulo="El modelo" descripcion="Qué tan bien predice la inasistencia y cuánto se podría reducir">
        <Selector<Vista> nombre="Sección" valor={vista} cambiar={setVista} opciones={[
          { valor: 'reduccion', texto: 'Reducción esperada' }, { valor: 'prediccion', texto: 'Desempeño' },
          { valor: 'aqui', texto: 'En este establecimiento' },
        ]} />
      </Encabezado>
      {vista === 'aqui' ? <Aqui /> : <Contenido q={q}>{(d) => (vista === 'reduccion' ? <Reduccion d={d} /> : <Prediccion d={d} />)}</Contenido>}
    </>
  )
}
