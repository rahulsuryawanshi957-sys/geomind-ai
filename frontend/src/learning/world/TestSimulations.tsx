import { useState } from 'react'

const SIMS = [
  { file: 'borehole-3d.html', name: 'Full borehole: drilling, SPT, UDS, rock coring' },
  { file: 'spt-3d.html', name: 'Standard Penetration Test' },
]

export default function TestSimulations() {
  const [file, setFile] = useState('')
  const url = `${import.meta.env.BASE_URL}${file}`
  return (
    <section className="glass rounded-2xl p-4 space-y-3">
      <h2 className="font-semibold text-slate-50">3D field simulations</h2>
      <div className="flex flex-wrap gap-2">
        {SIMS.map((s) => (
          <button key={s.file} aria-pressed={file === s.file} onClick={() => setFile(file === s.file ? '' : s.file)}
            className={`rounded-lg border px-3 py-2 text-sm text-slate-100 ${file === s.file ? 'border-violet-500' : 'border-slate-500/40'}`}>{s.name}</button>
        ))}
      </div>
      {file && (
        <>
          <iframe key={file} title="3D simulation" src={url} className="w-full h-[85vh] rounded-2xl border-0" />
          <a className="underline text-sm text-slate-400" href={url} target="_blank" rel="noreferrer">Open full screen</a>
        </>
      )}
      <p className="text-xs text-slate-400">Fictional, simulated data with its own soil profile. Other field and laboratory tests are not built yet.</p>
    </section>
  )
}
