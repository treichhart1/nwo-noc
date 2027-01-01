import {KeyboardEvent, PointerEvent, useState} from 'react'
import Table from './Table'
import './monitoring.css'

export type SeriesPoint = {at: string} & Record<string, number | string | boolean | null>
export type SeriesLine = {key: string; label: string}
const zone = {timeZone: 'America/New_York'} as const
export const stamp = (at: string | null | undefined) => at ? new Date(at).toLocaleString('en-US', zone) : 'Not recorded'
const W = 720, H = 220, LEFT = 66, RIGHT = 14, TOP = 12, BOTTOM = 28

function ceiling(value: number) {
  if (value <= 0) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  return [1, 2, 2.5, 5, 10].map(n => n * power).find(n => n >= value) ?? value
}
export const measured = (value: unknown, unit = '') => typeof value === 'number'
  ? `${Math.abs(value) >= 100 ? value.toFixed(0) : Math.abs(value) >= 1 ? value.toFixed(1) : value === 0 ? '0' : value.toFixed(3)}${unit}` : 'Not measured'

/** One unit per chart. Missing readings break the line and are never drawn as zero. */
export default function TimeSeries({title, unit, points, lines, fixedMax}: {title: string; unit: string; points: SeriesPoint[]; lines: SeriesLine[]; fixedMax?: number}) {
  const [active, setActive] = useState<number | null>(null)
  const values = points.flatMap(p => lines.map(l => p[l.key])).filter((v): v is number => typeof v === 'number')
  if (values.length < 2) return <figure className="mon-chart"><figcaption>{title}</figcaption><p>Not enough measured history for this range.</p></figure>
  const max = fixedMax ?? ceiling(Math.max(...values)), low = Math.min(...values), min = low < 0 ? -ceiling(-low) : 0
  const times = points.map(p => Date.parse(p.at)), first = times[0], last = times[times.length - 1]
  const x = (i: number) => LEFT + (W - LEFT - RIGHT) * (times[i] - first) / Math.max(1, last - first)
  const y = (v: number) => TOP + (H - TOP - BOTTOM) * (1 - (Math.min(v, max) - min) / (max - min))
  const gaps = times.slice(1).map((t, i) => t - times[i]).sort((a, b) => a - b), usual = gaps[Math.floor(gaps.length / 2)] || 60000
  const path = (key: string) => {
    let open = false, out = ''
    points.forEach((p, i) => {
      const v = p[key]
      if (typeof v !== 'number') { open = false; return }
      if (i && times[i] - times[i - 1] > usual * 2.5) open = false
      out += `${open ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`
      open = true
    })
    return out
  }
  const alone = (key: string, i: number) => typeof points[i][key] === 'number' && typeof points[i - 1]?.[key] !== 'number' && typeof points[i + 1]?.[key] !== 'number'
  const pointer = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect(), at = (e.clientX - box.left) / box.width * W
    setActive(times.reduce((best, _, i) => Math.abs(x(i) - at) < Math.abs(x(best) - at) ? i : best, 0))
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    setActive(i => Math.max(0, Math.min(points.length - 1, (i ?? points.length) + (e.key === 'ArrowLeft' ? -1 : 1))))
  }
  const ticks = [0, .5, 1].map(f => min + (max - min) * f)
  const short = (t: number) => new Date(t).toLocaleString('en-US', {...zone, month: 'numeric', day: 'numeric', hour: 'numeric', minute: '2-digit'})
  return <figure className="mon-chart">
    <figcaption>{title} <span className="mon-unit">({unit})</span></figcaption>
    {lines.length > 1 && <ul className="mon-legend">{lines.map((l, i) => <li key={l.key}><i className={`mon-key mon-s${i + 1}`} aria-hidden="true"/>{l.label}</li>)}</ul>}
    <div className="mon-plot">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0} aria-label={`${title}, ${lines.map(l => l.label).join(' and ')}, from ${short(first)} to ${short(last)}. Use the arrow keys to read values.`}
        onPointerMove={pointer} onPointerLeave={() => setActive(null)} onKeyDown={keys} onBlur={() => setActive(null)}>
        {ticks.map(t => <g key={t}><line className="mon-grid" x1={LEFT} x2={W - RIGHT} y1={y(t)} y2={y(t)}/><text className="mon-tick" x={LEFT - 8} y={y(t) + 4} textAnchor="end">{Number(t.toPrecision(3))}</text></g>)}
        <text className="mon-tick" x={LEFT} y={H - 8}>{short(first)}</text><text className="mon-tick" x={W - RIGHT} y={H - 8} textAnchor="end">{short(last)}</text>
        {active !== null && <line className="mon-cross" x1={x(active)} x2={x(active)} y1={TOP} y2={H - BOTTOM}/>}
        {lines.map((l, i) => <g key={l.key}><path className={`mon-line mon-s${i + 1}`} d={path(l.key)}/>
          {points.map((p, n) => (alone(l.key, n) || n === active) && typeof p[l.key] === 'number' && <circle key={n} className={`mon-dot mon-s${i + 1}`} cx={x(n)} cy={y(p[l.key] as number)} r={n === active ? 5 : 3}/>)}</g>)}
      </svg>
      {active !== null && <div className="mon-tip" style={x(active) > W / 2 ? {right: `${100 - x(active) / W * 100 + 2}%`} : {left: `${x(active) / W * 100 + 2}%`}}>
        <span>{stamp(points[active].at)}</span>{lines.map((l, i) => <span key={l.key}><i className={`mon-key mon-s${i + 1}`} aria-hidden="true"/><b>{measured(points[active][l.key], ` ${unit}`)}</b> {l.label}</span>)}</div>}
    </div>
    <details><summary>Show these values as a table</summary><Table><thead><tr><th>Time (America/New_York)</th>{lines.map(l => <th key={l.key}>{l.label} ({unit})</th>)}</tr></thead>
      <tbody>{[...points].reverse().map((p, i) => <tr key={i}><td>{stamp(p.at)}</td>{lines.map(l => <td key={l.key}>{measured(p[l.key])}</td>)}</tr>)}</tbody></Table></details>
  </figure>
}
