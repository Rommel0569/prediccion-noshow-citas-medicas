import { useApi } from '../api'
import { Barras, Cifras, Contenido, Encabezado, Nota, Seccion, Tabla } from '../ui'
import { num, pct } from '../formato'

function Roc({ fpr, tpr }: { fpr: number[]; tpr: number[] }) {
  const x = (v: number) => 40 + v * 320, y = (v: number) => 330 - v * 320
  return (
    <svg className="roc" viewBox="0 0 372 372" role="img" aria-label="Curva ROC del modelo frente al azar">
      <rect x={40} y={10} width={320} height={320} fill="none" stroke="#d9e1e8" />
      <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="#9aa9b8" strokeDasharray="5 5" />
      <polyline fill="none" stroke="#1f4e79" strokeWidth={2.5} points={fpr.map((v, i) => `${x(v)},${y(tpr[i])}`).join(' ')} />
      {[0, 0.5, 1].map((v) => (
        <g key={v}>
          <text x={x(v)} y={345} textAnchor="middle">{num(v, 1)}</text>
          <text x={34} y={y(v) + 4} textAnchor="end">{num(v, 1)}</text>
        </g>
      ))}
      <text x={200} y={366} textAnchor="middle">Tasa de falsos positivos</text>
      <text x={11} y={170} textAnchor="middle" transform="rotate(-90 11 170)">Tasa de verdaderos positivos</text>
    </svg>
  )
}

const dec3 = (v: number | null | undefined) => num(v, 3)

export default function Modelo() {
  const q = useApi('/modelo')
  return (
    <>
      <Encabezado titulo="Calidad del modelo" descripcion="Validación del desempeño predictivo sobre citas no usadas en el entrenamiento">
        {q.datos && `Modelo: ${q.datos.modelo_elegido}`}
      </Encabezado>
      <Contenido q={q}>{(d) => {
        const pr = d.prueba[d.modelo_elegido], comp = d.comparacion_prueba
        const mod = comp?.[comp.length - 1], azar = comp?.[0]
        return (
          <>
            <Cifras items={[
              { rotulo: 'AUC-ROC', valor: dec3(pr.auc), detalle: '0,5 equivale al azar' },
              { rotulo: 'PR-AUC', valor: dec3(pr.pr_auc) },
              ...(comp ? [{ rotulo: 'Inasistencias en el 20 % marcado', valor: pct(mod.captura_top), detalle: `frente a ${pct(azar.captura_top, 0)} al azar` }] : []),
              { rotulo: 'Brier', valor: dec3(pr.brier), detalle: 'menor es mejor' },
            ]} />
            <Nota>Partición temporal 80/20: entrenamiento {num(d.n.entrenamiento)} y validación {num(d.n.validacion)} citas (las más antiguas); prueba {num(d.n.prueba)} citas (las más recientes, sin intervenir en el entrenamiento). Fechas de las citas: {d.fechas.inicio} a {d.fechas.fin}.</Nota>
            <div className="dos">
              <Seccion titulo="Curva ROC en el 20 % de prueba"><div className="caja"><Roc fpr={d.roc.fpr} tpr={d.roc.tpr} /></div></Seccion>
              <Seccion titulo="Importancia de las variables">
                <div className="caja"><Barras formato={(v) => num(v, 4)} datos={d.importancia.map((i: any) => ({ rotulo: i.variable, valor: Math.max(i.valor, 0), destacado: true }))} /></div>
                <Nota>Caída del AUC al permutar cada variable.</Nota>
              </Seccion>
            </div>
            <Seccion titulo="Comparación de algoritmos">
              <Tabla filas={Object.entries(d.prueba)} clave={(f: any) => f[0]} columnas={[
                { titulo: 'Algoritmo', ver: (f: any) => f[0] },
                { titulo: 'AUC', ver: (f: any) => dec3(f[1].auc), num: true },
                { titulo: 'PR-AUC', ver: (f: any) => dec3(f[1].pr_auc), num: true },
                { titulo: 'Recall', ver: (f: any) => dec3(f[1].recall), num: true },
                { titulo: 'Precisión', ver: (f: any) => dec3(f[1].precision), num: true },
                { titulo: 'F1', ver: (f: any) => dec3(f[1].f1), num: true },
                { titulo: 'Umbral', ver: (f: any) => dec3(f[1].umbral), num: true },
              ]} />
              <Nota>Recall, precisión y F1 consideran como positivo el nivel de riesgo alto.</Nota>
            </Seccion>
            <div className="dos">
              {comp && (
                <Seccion titulo="Mejora frente a no usar modelo">
                  <Tabla filas={comp} clave={(f: any) => f.metodo} columnas={[
                    { titulo: 'Método', largo: true, ver: (f: any) => f.metodo },
                    { titulo: 'AUC total', ver: (f: any) => dec3(f.auc_total), num: true },
                    { titulo: 'AUC agendadas', ver: (f: any) => dec3(f.auc_agendadas), num: true },
                    { titulo: 'En el 20 % marcado', ver: (f: any) => pct(f.captura_top), num: true },
                  ]} />
                  <Nota>Con la misma capacidad de contacto, el modelo encuentra {pct(mod.captura_top / azar.captura_top - 1, 0)} más inasistencias que elegir al azar.</Nota>
                </Seccion>
              )}
              <Seccion titulo="Desempeño por anticipación">
                <Tabla filas={d.por_tramo_anticipacion} clave={(f: any) => f.tramo} columnas={[
                  { titulo: 'Anticipación (días)', ver: (f: any) => f.tramo },
                  { titulo: 'Citas', ver: (f: any) => num(f.citas), num: true },
                  { titulo: 'Inasistencia', ver: (f: any) => pct(f.inasistencia), num: true },
                  { titulo: 'AUC', ver: (f: any) => dec3(f.auc), num: true },
                ]} />
                <Nota>Dentro de cada tramo el desempeño es menor: la anticipación es el factor dominante. AUC sin las citas del mismo día: {dec3(d.auc_prueba_sin_citas_mismo_dia)}.</Nota>
              </Seccion>
            </div>
            {d.segmentacion && (
              <Seccion titulo="Modelo único frente a modelos por grupo">
                <Tabla filas={d.segmentacion} clave={(f: any) => f.enfoque} columnas={[
                  { titulo: 'Enfoque', largo: true, ver: (f: any) => f.enfoque },
                  { titulo: 'AUC citas agendadas', ver: (f: any) => num(f.auc_agendadas, 4), num: true },
                  { titulo: 'Inasistencias en el 20 % marcado', ver: (f: any) => pct(f.captura_top_agendadas), num: true },
                ]} />
                <Nota>Separar el modelo por grupos no mejora el desempeño con estos datos; la segmentación se aplica en la decisión de contacto.</Nota>
              </Seccion>
            )}
            {d.pruebas && (
              <Seccion titulo="Pruebas del sistema">
                <Tabla filas={d.pruebas.pruebas} clave={(f: any) => f.prueba} columnas={[
                  { titulo: 'Verificación', largo: true, ver: (f: any) => f.prueba },
                  { titulo: 'Resultado', ver: (f: any) => f.resultado },
                ]} />
                <div style={{ marginTop: 12 }}>
                  <Tabla filas={d.pruebas.por_grupo} clave={(f: any) => f.grupo} columnas={[
                    { titulo: 'Grupo de anticipación', largo: true, ver: (f: any) => f.grupo },
                    { titulo: 'Casos', ver: (f: any) => f.casos, num: true },
                    { titulo: 'Riesgo promedio', ver: (f: any) => pct(f.riesgo_promedio), num: true },
                    { titulo: 'Llamadas', ver: (f: any) => f.llamadas, num: true },
                    { titulo: 'Mensajes', ver: (f: any) => f.mensajes, num: true },
                    { titulo: 'Visitas', ver: (f: any) => f.visitas, num: true },
                    { titulo: 'Sin acción', ver: (f: any) => f.sin_accion, num: true },
                    { titulo: 'Costo (S/)', ver: (f: any) => num(f.costo, 2), num: true },
                  ]} />
                </div>
                <Nota>Verificaciones automáticas sobre 100 casos de prueba generados para Arequipa; no corresponden a pacientes reales.</Nota>
              </Seccion>
            )}
          </>
        )
      }}</Contenido>
    </>
  )
}
