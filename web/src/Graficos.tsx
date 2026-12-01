import { useState } from 'react'

export const AZUL = '#2a78d6'
export const NARANJA = '#c75a1e'
export const GRIS = '#8a97a3'

export const dec = (v: number, d = 3) => v.toFixed(d).replace('.', ',')

export interface Serie { nombre: string; color: string; puntos: [number, number][]; discontinua?: boolean }

const A = 460, H = 300, IZQ = 46, DER = 12, ARR = 10, ABA = 40

/** Valor de la serie en `x`, interpolando entre sus puntos. */
function en(p: [number, number][], x: number) {
  if (x <= p[0][0]) return p[0][1]
  for (let i = 1; i < p.length; i++) {
    const [a, b] = [p[i - 1], p[i]]
    if (x <= b[0]) return b[0] === a[0] ? b[1] : a[1] + ((x - a[0]) / (b[0] - a[0])) * (b[1] - a[1])
  }
  return p[p.length - 1][1]
}

/** Gráfico de líneas con ejes de 0 a `max`; al pasar el cursor muestra el valor de cada serie. */
export function Lineas({ titulo, series, ejeX, ejeY, maxX = 1, maxY = 1, formato = (v: number) => dec(v, 2) }: {
  titulo: string; series: Serie[]; ejeX: string; ejeY: string; maxX?: number; maxY?: number; formato?: (v: number) => string
}) {
  const [cursor, setCursor] = useState<number | null>(null)
  const x = (v: number) => IZQ + (v / maxX) * (A - IZQ - DER)
  const y = (v: number) => H - ABA - (v / maxY) * (H - ABA - ARR)
  const marcas = [0, 0.25, 0.5, 0.75, 1]
  return (
    <figure className="grafico">
      <figcaption>{titulo}</figcaption>
      <svg viewBox={`0 0 ${A} ${H}`} role="img" aria-label={titulo}
        onPointerLeave={() => setCursor(null)}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          const v = (((e.clientX - r.left) / r.width) * A - IZQ) / (A - IZQ - DER)
          setCursor(v >= 0 && v <= 1 ? v * maxX : null)
        }}>
        {marcas.map((m) => (
          <g key={m}>
            <line x1={IZQ} x2={A - DER} y1={y(m * maxY)} y2={y(m * maxY)} className="guia" />
            <text x={IZQ - 6} y={y(m * maxY) + 4} textAnchor="end">{formato(m * maxY)}</text>
            <text x={x(m * maxX)} y={H - ABA + 16} textAnchor="middle">{formato(m * maxX)}</text>
          </g>
        ))}
        <text x={(IZQ + A - DER) / 2} y={H - 6} textAnchor="middle">{ejeX}</text>
        <text transform={`translate(11 ${(H - ABA + ARR) / 2}) rotate(-90)`} textAnchor="middle">{ejeY}</text>
        {series.map((s) => (
          <polyline key={s.nombre} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.discontinua ? '5 4' : undefined}
            points={s.puntos.map(([a, b]) => `${x(a)},${y(Math.min(b, maxY))}`).join(' ')} />
        ))}
        {cursor !== null && (
          <g>
            <line x1={x(cursor)} x2={x(cursor)} y1={ARR} y2={H - ABA} className="cursor" />
            {series.map((s) => <circle key={s.nombre} cx={x(cursor)} cy={y(Math.min(en(s.puntos, cursor), maxY))} r={4} fill={s.color} stroke="#fff" strokeWidth={2} />)}
          </g>
        )}
      </svg>
      <ul className="leyenda">
        {series.map((s) => (
          <li key={s.nombre}>
            <i style={{ borderTopColor: s.color, borderTopStyle: s.discontinua ? 'dashed' : 'solid' }} />
            {s.nombre}{cursor !== null && <b>{formato(en(s.puntos, cursor))}</b>}
          </li>
        ))}
      </ul>
      <p className="lectura">{cursor !== null ? `${ejeX}: ${formato(cursor)}` : 'Pase el cursor sobre el gráfico para ver los valores.'}</p>
    </figure>
  )
}

/** Barras horizontales agrupadas, con el valor escrito junto a cada barra. */
export function Barras({ titulo, grupos, series, formato, max }: {
  titulo: string; series: { nombre: string; color: string }[]
  grupos: { nombre: string; valores: number[] }[]; formato: (v: number) => string; max?: number
}) {
  const tope = max ?? Math.max(...grupos.flatMap((g) => g.valores)) * 1.001
  return (
    <figure className="grafico">
      <figcaption>{titulo}</figcaption>
      <div className="barras">
        {grupos.map((g) => (
          <div key={g.nombre} className="grupo">
            <span>{g.nombre}</span>
            <div>
              {g.valores.map((v, i) => (
                <div key={series[i].nombre} className="barra" title={`${series[i].nombre}: ${formato(v)}`}>
                  <i style={{ width: `${(Math.max(v, 0) / tope) * 82}%`, background: series[i].color }} /><em>{formato(v)}</em>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      {series.length > 1 && (
        <ul className="leyenda">
          {series.map((s) => <li key={s.nombre}><i style={{ borderTopColor: s.color, borderTopWidth: 8 }} />{s.nombre}</li>)}
        </ul>
      )}
    </figure>
  )
}
