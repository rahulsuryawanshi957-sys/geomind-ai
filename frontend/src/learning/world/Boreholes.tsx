import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { ZONES } from './Geology'

type Borehole = { chainage: number; depth: number; interval: number; piezometer: boolean; reason: string }
type Section = { name: string; length: number }

// Simulated log from the fictional zone at this chainage. N values are invented, not a correlation.
function logFor(b: Borehole, length: number) {
  const zone = ZONES.find((z) => b.chainage / length <= z.to) ?? ZONES[ZONES.length - 1]
  let top = 0
  const rows: { from: number; to: number; name: string; data: string }[] = []
  for (const [name, h, , vs] of zone.layers) {
    if (top >= b.depth) break
    const to = Math.min(top + h, b.depth)
    const rock = /rock|basalt|limestone/i.test(name) && !/completely|residual/i.test(name)
    let data: string
    if (rock) {
      const rec = Math.min(98, Math.round(30 + vs / 25))
      data = `Core recovery ${rec}%, RQD ${Math.max(0, rec - 22)}%`
    } else {
      const values: string[] = []
      for (let d = Math.ceil(top / b.interval) * b.interval; d < to; d += b.interval) {
        if (d === 0) continue
        const n = Math.max(1, Math.round((vs / 100) ** 2 * 3 + Math.sin(d * 3 + b.chainage) * 1.5))
        values.push(`${d} m: ${n > 50 ? '>50' : n}`)
      }
      data = values.length ? `SPT N: ${values.join(', ')}` : 'No SPT in this interval'
    }
    rows.push({ from: top, to, name, data })
    top += h
  }
  return { zone, rows }
}

export default function Boreholes({ projectId, sections }: { projectId: string; sections: Section[] }) {
  const length = sections.reduce((t, s) => t + s.length, 0)
  const [list, setList] = useState<Borehole[] | null>(null)
  const [draft, setDraft] = useState<Borehole>({ chainage: 500, depth: 20, interval: 1.5, piezometer: false, reason: '' })
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.boreholes(projectId).then((r) => setList(r.data as Borehole[])).catch(() => setMessage('Boreholes could not be loaded. Reload the page.'))
  }, [projectId])

  async function save(next: Borehole[]) {
    setBusy(true)
    setMessage('Saving...')
    try {
      setList((await api.saveBoreholes(projectId, next)).data as Borehole[])
      setMessage('Saved.')
      return true
    } catch {
      setMessage('Not saved. Check the values and try again.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function add() {
    if (list && (await save([...list, draft].sort((a, b) => a.chainage - b.chainage)))) setDraft({ ...draft, reason: '' })
  }

  const valid = draft.chainage >= 0 && draft.chainage <= length && draft.depth >= 1 && draft.depth <= 200 && draft.reason.trim().length >= 3
  let from = 0
  const uncovered = sections.filter((s) => {
    const a = from
    from += s.length
    return !(list ?? []).some((b) => b.chainage >= a && b.chainage <= a + s.length)
  })
  const points = [0, ...(list ?? []).map((b) => Math.min(b.chainage, length)), length]
  const gap = Math.max(...points.slice(1).map((p, i) => p - points[i]))
  const input = 'gm-input w-full !py-1.5 text-sm'

  return (
    <section className="glass rounded-2xl p-4 space-y-3 text-sm text-slate-300">
      <h2 className="font-semibold text-base text-slate-50">Investigation planning and boreholes</h2>
      <p className="text-xs">No fixed spacing or depth fits every project. Decide from the structure, loads, geology, uncertainty, codes and specifications. Logs below are simulated.</p>
      <div className="grid grid-cols-2 gap-2">
        <label>Chainage (m)<input type="number" className={input} value={draft.chainage} onChange={(e) => setDraft({ ...draft, chainage: Math.round(Number(e.target.value)) })} /></label>
        <label>Depth (m)<input type="number" className={input} value={draft.depth} onChange={(e) => setDraft({ ...draft, depth: Math.round(Number(e.target.value)) })} /></label>
        <label>SPT interval
          <select className={input} value={draft.interval} onChange={(e) => setDraft({ ...draft, interval: Number(e.target.value) })}>
            {[1.5, 3].map((v) => <option key={v} value={v}>{v} m</option>)}
          </select>
        </label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={draft.piezometer} onChange={(e) => setDraft({ ...draft, piezometer: e.target.checked })} />Install piezometer</label>
        <label className="col-span-2">Why here, and why this depth?<input className={input} value={draft.reason} onChange={(e) => setDraft({ ...draft, reason: e.target.value })} /></label>
      </div>
      <button className="rounded-lg bg-violet-600 text-white px-4 py-2 disabled:opacity-50" disabled={!list || !valid || busy} onClick={add}>Drill and save</button>
      {message && <p role="status">{message}</p>}

      {list && (
        <p>{list.length} boreholes. Longest stretch without one: {gap} m. Sections with none: {uncovered.map((s) => s.name).join(', ') || 'none'}.</p>
      )}

      {list?.map((b, i) => {
        const { zone, rows } = logFor(b, length)
        return (
          <details key={i} className="rounded-xl border border-slate-500/30 p-2">
            <summary className="cursor-pointer text-slate-100">BH-{i + 1} at {b.chainage} m, {b.depth} m deep</summary>
            <p className="mt-1">Reason: {b.reason}</p>
            {rows.map((r) => <p key={r.from} className="border-t border-slate-500/30 py-1"><b>{r.from} to {r.to} m: {r.name}</b><br />{r.data}</p>)}
            <p>{b.depth > zone.water ? `Water struck at about ${zone.water} m.` : 'No water met within this depth.'}{b.piezometer && ' Piezometer installed for monitoring.'}</p>
            <button className="text-red-500" disabled={busy} onClick={() => window.confirm('Delete this borehole?') && save(list.filter((_, n) => n !== i))}>Delete</button>
          </details>
        )
      })}
    </section>
  )
}
