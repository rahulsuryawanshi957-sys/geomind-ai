import { useState } from 'react'
import { Link } from 'react-router-dom'
import { project, stages } from './metro'

const ch = (m: number) => `CH ${Math.floor(m / 1000)}+${String(m % 1000).padStart(3, '0')}`

export default function Workspace() {
  const length = Math.max(...project.segments.map((s) => s.to))
  const [at, setAt] = useState(0)
  const current = project.segments.find((s) => at >= s.from && at < s.to) ?? project.segments[project.segments.length - 1]

  return (
    <div className="p-4 md:p-8 max-w-5xl mx-auto space-y-4">
      <header>
        <h1 className="text-2xl font-display font-semibold text-slate-50">{project.name}</h1>
        <p className="text-sm text-slate-400">{project.id}. Fictional training data. Heights are exaggerated.</p>
      </header>

      <iframe title="3D metro model" src={`${import.meta.env.BASE_URL}metro-3d.html`} className="w-full h-[80vh] rounded-2xl border-0" />
      <a className="underline text-sm text-slate-400" href={`${import.meta.env.BASE_URL}metro-3d.html`} target="_blank" rel="noreferrer">Open 3D model full screen</a>

      <div className="glass rounded-2xl p-3 space-y-2">
        <h2 className="text-sm text-slate-400">Inspect a section by chainage</h2>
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
