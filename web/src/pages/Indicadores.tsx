import { useApi } from '../api'
import { Barras, Cifras, Contenido, Encabezado, Nota, Seccion, Tabla } from '../ui'
import { num, pct, soles } from '../formato'

export default function Indicadores() {
  const q = useApi('/indicadores')
  return (
    <>
      <Encabezado titulo="Indicadores de gestión" descripcion="Impacto de la estrategia de contacto frente a la práctica actual">
        Evaluación sobre citas reales no usadas en el entrenamiento
      </Encabezado>
      <Contenido q={q}>{(d) => {
        const est: any[] = d.estrategias
        const fila = (t: string) => est.find((e) => e.estrategia.includes(t))
        const actual = fila('práctica actual'), sistema = fila('Sistema propuesto sin visitas'), todas = fila('Llamar a todas')
        const total = est[0].inasistencias_reales
        const m = d.muestras, ef = d.efecto
        return (
          <>
            <Cifras items={[
              { rotulo: 'Inasistencias evitadas (sistema)', valor: pct(sistema.evitadas / total), detalle: `${num(sistema.evitadas)} de ${num(total)} reales de la prueba` },
              { rotulo: 'Evitadas con la práctica actual', valor: pct(actual.evitadas / total), detalle: 'SMS a todas las citas' },
              { rotulo: 'Costo por inasistencia evitada', valor: soles(sistema.costo_por_evitada), detalle: `práctica actual: ${soles(actual.costo_por_evitada)}` },
              { rotulo: 'Efecto frente a llamar a todos', valor: pct(sistema.evitadas / todas.evitadas, 0), detalle: `con ${pct(sistema.costo_total / todas.costo_total, 0)} del costo` },
            ]} />
            <Seccion titulo="Inasistencias evitadas por estrategia">
              <div className="caja">
                <Barras datos={[...est].sort((a, b) => b.evitadas - a.evitadas)
                  .map((e) => ({ rotulo: e.estrategia, valor: e.evitadas, destacado: e.estrategia.includes('sin visitas') }))} />
              </div>
              <div style={{ marginTop: 12 }}>
                <Tabla filas={est} clave={(e: any) => e.estrategia} columnas={[
                  { titulo: 'Estrategia', largo: true, ver: (e: any) => e.estrategia },
                  { titulo: 'Evitadas', ver: (e: any) => num(e.evitadas), num: true },
                  { titulo: 'Tasa resultante', ver: (e: any) => pct(e.tasa_resultante), num: true },
                  { titulo: 'Reducción', ver: (e: any) => pct(e.reduccion_relativa), num: true },
                  { titulo: 'Costo (S/)', ver: (e: any) => num(e.costo_total), num: true },
                  { titulo: 'S/ por evitada', ver: (e: any) => num(e.costo_por_evitada, 2), num: true },
                  { titulo: 'Llamadas', ver: (e: any) => num(e.llamadas), num: true },
                ]} />
              </div>
              <Nota>Una inasistencia alcanzada por un canal se evita con la probabilidad del efecto de ese canal: mensajes, medido en los datos por anticipación; llamada y visita, según la literatura. Mensajes y llamadas solo llegan a quien tiene celular.</Nota>
            </Seccion>
            <Seccion titulo="Priorización con el modelo">
              <Cifras items={[
                { rotulo: 'Inasistencias en 100 citas', valor: num(m.inasistencias_promedio, 1) },
                { rotulo: 'Halladas en 20 citas (modelo)', valor: num(m.encontradas_modelo, 1) },
                { rotulo: 'Halladas en 20 citas (azar)', valor: num(m.encontradas_azar, 1) },
                { rotulo: 'El modelo supera al azar', valor: pct(m.modelo_supera_azar_pct, 0), detalle: 'de las muestras' },
              ]} />
              <Nota>Promedio de {num(m.n_muestras)} grupos de 100 citas reales. Con la regla de solo anticipación: {num(m.encontradas_regla_anticipacion, 1)}.</Nota>
            </Seccion>
            {ef && (
              <Seccion titulo="Efecto del recordatorio por SMS">
                <Tabla filas={ef.tramos} clave={(t: any) => t.tramo_dias} columnas={[
                  { titulo: 'Anticipación (días)', ver: (t: any) => t.tramo_dias },
                  { titulo: 'Citas', ver: (t: any) => num(t.citas), num: true },
                  { titulo: 'Sin SMS', ver: (t: any) => pct(t.sin_sms), num: true },
                  { titulo: 'Con SMS', ver: (t: any) => pct(t.con_sms), num: true },
                  { titulo: 'Puntos menos', ver: (t: any) => num(t.puntos_menos, 1), num: true },
                  { titulo: 'Reducción', ver: (t: any) => pct(t.reduccion_relativa), num: true },
                ]} />
                <Nota>Reducción ajustada por anticipación (Mantel-Haenszel): <b>{pct(ef.reduccion_relativa)}</b>. La comparación sin ajustar sería engañosa: el SMS solo se envió a citas con tres o más días de anticipación, que son las que más se pierden. Es una asociación observacional; el efecto de cada canal debe confirmarse con un piloto.</Nota>
              </Seccion>
            )}
            <div className="dos">
              <Seccion titulo="Escenarios de impacto">
                <Tabla filas={d.escenarios} clave={(e: any) => e.escenario} columnas={[
                  { titulo: 'Escenario', ver: (e: any) => e.escenario },
                  { titulo: 'Reducción', ver: (e: any) => pct(e.reduccion_relativa), num: true },
                  { titulo: 'Inasistencia resultante', ver: (e: any) => pct(e.inasistencia_resultante), num: true },
                  { titulo: 'Respaldo', largo: true, ver: (e: any) => e.respaldo },
                ]} />
              </Seccion>
              <Seccion titulo="Confirmación en campo">
                <Tabla filas={Object.entries(d.piloto.citas_por_grupo_para_detectar)} clave={(p: any) => p[0]} columnas={[
                  { titulo: 'Reducción relativa a detectar', ver: (p: any) => p[0] },
                  { titulo: 'Citas por grupo', ver: (p: any) => num(p[1]), num: true },
                ]} />
                <Nota>Estos resultados son una simulación con inasistencias reales. Para confirmar el efecto de cada canal se recomienda un piloto aleatorizado de este tamaño.</Nota>
              </Seccion>
            </div>
          </>
        )
      }}</Contenido>
    </>
  )
}
