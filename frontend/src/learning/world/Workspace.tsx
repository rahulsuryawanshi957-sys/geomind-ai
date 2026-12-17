import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { project, stages } from './metro'
import Geology from './Geology'
import Boreholes from './Boreholes'
import TestSimulations from './TestSimulations'

type Kind = 'surface' | 'elevated' | 'river' | 'underground'
type Section = { name: string; kind: Kind; length: number; asks: string[] }
type Project = { name: string; segments: Section[] }

const LEVEL: Record<Kind, number> = { surface: 1, elevated: 7, river: 7, underground: -11 }
const initial: Project = {
  name: project.name,
  segments: project.segments.map((s) => ({ name: s.name, kind: s.kind, length: s.to - s.from, asks: s.asks })),
}
const src = (p: Project) =>
  `${import.meta.env.BASE_URL}metro-3d.html#${encodeURIComponent(JSON.stringify(p.segments.map((s) => [s.name, s.kind, s.length])))}`

export default function Workspace() {
  const [saved, setSaved] = useState<Project | null>(null)
  const [draft, setDraft] = useState<Project>(initial)
  const [message, setMessage] = useState('')

  useEffect(() => {
    api.learningProject(project.id).then((r) => {
      const p = (r.data as Project | null) ?? initial
      setSaved(p)
      setDraft(p)
    }).catch(() => setMessage('Project could not be loaded. Reload the page before editing.'))
  }, [])

  const set = (i: number, patch: Partial<Section>) =>
    setDraft({ ...draft, segments: draft.segments.map((s, n) => (n === i ? { ...s, ...patch } : s)) })
  const total = draft.segments.reduce((t, s) => t + (s.length || 0), 0)
  const steep = draft.segments.slice(1).filter((s, i) => {
    const prev = draft.segments[i]
    return Math.abs(LEVEL[s.kind] - LEVEL[prev.kind]) / ((s.length + prev.length) / 2) > 0.04
  })
  const invalid = !draft.name.trim() || draft.segments.some((s) => !s.name.trim() || !(s.length >= 50))

  async function save() {
    setMessage('Saving...')
    try {
      const r = await api.saveLearningProject(project.id, draft)
      setSaved(r.data as Project)
      setMessage('Saved.')
    } catch {
      setMessage('Not saved. Check the values and try again.')
    }
  }

  const input = 'gm-input !py-1.5 text-sm'
  return (
    <div className="p-4 md:p-8 max-w-5xl mx-auto space-y-4">
      <h1 className="text-2xl font-display font-semibold text-slate-50">{saved?.name ?? initial.name}</h1>
      <p className="text-sm text-slate-400">{project.id}. Fictional training data. Heights are exaggerated.</p>

      {saved && (
        <>
          <iframe key={src(saved)} title="3D metro model" src={src(saved)} className="w-full h-[80vh] rounded-2xl border-0" />
          <a className="underline text-sm text-slate-400" href={src(saved)} target="_blank" rel="noreferrer">Open 3D model full screen</a>
        </>
      )}

      <details className="glass rounded-2xl p-4">
        <summary className="cursor-pointer font-semibold text-slate-50">Structure builder ({(total / 1000).toFixed(2)} km)</summary>
        <div className="mt-3 space-y-3">
          <input aria-label="Project name" className={`${input} w-full`} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
          {draft.segments.map((s, i) => (
            <div key={i} className="grid grid-cols-2 gap-2 border-t border-slate-500/30 pt-2">
              <input aria-label="Section name" className={`${input} col-span-2`} value={s.name} onChange={(e) => set(i, { name: e.target.value })} />
              <select aria-label="Section type" className={input} value={s.kind} onChange={(e) => set(i, { kind: e.target.value as Kind })}>
                {Object.keys(LEVEL).map((k) => <option key={k}>{k}</option>)}
              </select>
              <input aria-label="Length in metres" type="number" min={50} step={50} className={input} value={s.length || ''} onChange={(e) => set(i, { length: Math.round(Number(e.target.value)) })} />
              <button className="text-sm text-red-500 text-left disabled:opacity-40" disabled={draft.segments.length === 1}
                onClick={() => setDraft({ ...draft, segments: draft.segments.filter((_, n) => n !== i) })}>Remove section</button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <button className="rounded-lg border border-slate-500/40 px-3 py-2 text-sm text-slate-100"
              onClick={() => setDraft({ ...draft, segments: [...draft.segments, { name: 'New section', kind: 'elevated', length: 500, asks: [] }] })}>Add section</button>
            <button className="rounded-lg border border-slate-500/40 px-3 py-2 text-sm text-slate-100" onClick={() => setDraft(initial)}>Restore default</button>
            <button className="rounded-lg bg-violet-600 text-white px-4 py-2 text-sm disabled:opacity-50" disabled={!saved || invalid} onClick={save}>Save and rebuild 3D</button>
          </div>
          {steep.length > 0 && <p className="text-sm text-amber-500">Possibly steep gradient entering: {steep.map((s) => s.name).join(', ')}. Make these sections longer. Check against project alignment criteria.</p>}
        </div>
      </details>
      {message && <p role="status" className="text-sm text-slate-300">{message}</p>}

      <TestSimulations />

      {saved && <Geology length={saved.segments.reduce((t, s) => t + s.length, 0)} />}

      {saved && <Boreholes projectId={project.id} sections={saved.segments} />}

      <section className="space-y-2">
        <h2 className="font-semibold text-slate-50">Sections and investigation questions</h2>
        {saved?.segments.map((s, i) => {
          const from = saved.segments.slice(0, i).reduce((t, v) => t + v.length, 0)
          return (
            <details key={i} className="glass rounded-xl p-3 text-sm text-slate-300">
              <summary className="cursor-pointer text-slate-100">{s.name} ({from} to {from + s.length} m)</summary>
              <ul className="list-disc pl-5 mt-2">{(s.asks.length ? s.asks : ['Write down what your investigation must answer here.']).map((a) => <li key={a}>{a}</li>)}</ul>
            </details>
          )
        })}
      </section>

      <p className="text-xs text-slate-400">Next stages, not built yet: {stages.slice(3).map(([v]) => v).join(', ')}.</p>
      <div className="flex gap-4 text-sm">
        <Link className="underline text-slate-400" to="/learning/1/effective-stress">Effective stress</Link>
        <Link className="underline text-slate-400" to="/learning/reference">Reference library</Link>
      </div>
    </div>
  )
}
