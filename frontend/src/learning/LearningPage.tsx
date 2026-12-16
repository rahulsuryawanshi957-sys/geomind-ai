import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { worlds, lessons } from './data'
import EffectiveStress from './EffectiveStress'

export default function LearningPage() {
  const { worldId, lessonId } = useParams()
  const [done, setDone] = useState<string[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.learningProgress().then((r) => setDone(r.completed)).catch(() => setError('Progress could not be loaded. Reload the page.'))
  }, [])

  const world = worlds.find((w) => w.id === worldId)
  const lesson = lessons.find((l) => l.id === lessonId && l.worldId === worldId)
  const inWorld = lessons.filter((l) => l.worldId === worldId)

  async function toggle(id: string) {
    setBusy(true)
    setError('')
    try {
      setDone((await api.setLearningProgress(id, !done.includes(id))).completed)
    } catch {
      setError('Progress was not saved. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="p-4 md:p-8 max-w-3xl mx-auto space-y-4">
      {world && <Link className="text-sm underline text-slate-400" to={lesson ? `/learning/${world.id}` : '/learning/reference'}>Back</Link>}
      <h1 className="text-2xl font-display font-semibold text-slate-50">{lesson?.title ?? world?.name ?? 'RaahiGeo Learning'}</h1>
      {error && <p role="alert" className="text-sm text-red-500">{error}</p>}

      {!world && (
        <>
          <p className="text-sm text-slate-400">{done.length} of {lessons.length} available lessons completed. 16 worlds planned.</p>
          <ol className="space-y-2">
            {worlds.map((w) => {
              const count = lessons.filter((l) => l.worldId === w.id).length
              return (
                <li key={w.id}>
                  <Link to={`/learning/${w.id}`} className="glass rounded-xl p-3 flex justify-between gap-3">
                    <span className="text-slate-100">{w.id}. {w.name}</span>
                    <span className="text-xs text-slate-400 shrink-0">{count ? `${count} lesson` : 'Not started'}</span>
                  </Link>
                </li>
              )
            })}
          </ol>
        </>
      )}

      {world && !lesson && (inWorld.length ? inWorld.map((l) => (
        <Link key={l.id} to={`/learning/${world.id}/${l.id}`} className="glass rounded-xl p-4 block text-slate-100">
          {l.title}{done.includes(l.id) && ' (completed)'}
        </Link>
      )) : <p className="text-slate-400">No lessons here yet. Start with <Link className="underline" to="/learning/1">Engineering Fundamentals</Link>.</p>)}

      {lesson && (
        <>
          <EffectiveStress />
          <button disabled={busy} onClick={() => toggle(lesson.id)} className="rounded-lg bg-violet-600 text-white px-4 py-2 text-sm disabled:opacity-50">
            {done.includes(lesson.id) ? 'Mark as not completed' : 'Mark as completed'}
          </button>
        </>
      )}
    </div>
  )
}
