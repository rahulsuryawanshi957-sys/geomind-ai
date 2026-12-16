import { useState } from 'react'
import { Link } from 'react-router-dom'
import { project, stages, Segment } from './metro'

const COLOR: Record<Segment['kind'], string> = { surface: '#a16207', elevated: '#7c3aed', river: '#0284c7', underground: '#475569' }
const DECK: Record<Segment['kind'], number> = { surface: 62, elevated: 32, river: 32, underground: 98 }
const ch = (m: number) => `CH ${Math.floor(m / 1000)}+${String(m % 1000).padStart(3, '0')}`

export default function Workspace() {
  const length = Math.max(...project.segments.map((s) => s.to))
  const [at, setAt] = useState(0)
  const current = project.segments.find((s) => at >= s.from && at < s.to) ?? project.segments[project.segments.length - 1]
  const x = (m: number) => (m / length) * 1000

  return (
    <div className="p-4 md:p-8 max-w-5xl mx-auto space-y-4">
      <header>
        <h1 className="text-2xl font-display font-semibold text-slate-50">{project.name}</h1>
        <p className="text-sm text-slate-400">{project.id}. Fictional training data. Schematic, not to scale vertically.</p>
      </header>

      <div className="glass rounded-2xl p-3 space-y-2">
        <div className="overflow-x-auto">
          <svg viewBox="0 0 1000 130" className="min-w-[640px] w-full text-slate-400" role="img" aria-label="Metro alignment long section">
            <path d="M0 65H1000" stroke="currentColor" strokeDasharray="6" />
            {project.segments.map((s) => (
              <g key={s.from} onClick={() => setAt(s.from)} className="cursor-pointer">
                <rect x={x(s.from)} y="0" width={x(s.to - s.from)} height="130" fill={s === current ? COLOR[s.kind] : 'transparent'} opacity="0.15" />
                <path d={`M${x(s.from) + 1} ${DECK[s.kind]}H${x(s.to) - 1}`} stroke={COLOR[s.kind]} strokeWidth="9" />
              </g>
            ))}
            <path d={`M${x(at)} 0V130`} stroke="#f97316" strokeWidth="3" />
          </svg>
        </div>
        <label className="block text-sm text-slate-100">
          {ch(at)}
          <input type="range" min={0} max={length} step={50} value={at} onChange={(e) => setAt(Number(e.target.value))} className="w-full" />
        </label>
      </div>

      <section className="glass rounded-2xl p-4 space-y-2" aria-live="polite">
        <h2 className="font-semibold text-slate-50">{current.name}</h2>
        <p className="text-sm text-slate-400">{ch(current.from)} to {ch(current.to)}</p>
        <p className="text-sm text-slate-100">Questions your investigation must answer:</p>
        <ul className="list-disc pl-5 text-sm text-slate-300">{current.asks.map((a) => <li key={a}>{a}</li>)}</ul>
        <p className="text-sm text-slate-400">Ground conditions are unknown here: boreholes and strata are not built yet.</p>
        <p className="text-sm"><Link className="underline text-slate-100" to="/learning/1/effective-stress">Learn: effective stress and water table</Link></p>
      </section>

      <section>
        <h2 className="font-semibold text-slate-50 mb-2">Engineering workflow</h2>
        <ol className="grid grid-cols-2 md:grid-cols-5 gap-2">
          {stages.map(([verb, what], i) => (
            <li key={verb} className="glass rounded-xl p-3">
              <div className="text-sm text-slate-100">{verb}</div>
              <div className="text-xs text-slate-400">{what}: {i === 1 ? 'first view' : 'not built yet'}</div>
            </li>
          ))}
        </ol>
      </section>

      <Link className="underline text-sm text-slate-400" to="/learning/reference">Reference library (16 engineering domains)</Link>
    </div>
  )
}
