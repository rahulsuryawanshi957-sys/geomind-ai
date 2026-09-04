import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Download, Upload, FlaskConical, Trash2, ChevronDown, ChevronUp, AlertTriangle, Loader2 } from 'lucide-react'
import { api } from '../../api/client'

type UploadPhase = 'idle' | 'uploading' | 'processing' | 'done'

export default function LabDataImport() {
  const [boreholes, setBoreholes] = useState<any[]>([])
  const [phase, setPhase] = useState<UploadPhase>('idle')
  const [progress, setProgress] = useState(0)
  const [warnings, setWarnings] = useState<string[]>([])
  const [projectNotes, setProjectNotes] = useState<string[]>([])
  const [error, setError] = useState('')
  const [duplicateFile, setDuplicateFile] = useState<File | null>(null)
  const [expanded, setExpanded] = useState<string | null>(null)

  async function load() {
    try { setBoreholes(await api.listBoreholes()) } catch { /* ignore on first load */ }
  }
  useEffect(() => { load() }, [])

  async function handleUpload(file: File, force = false) {
    setPhase('uploading'); setProgress(0); setError(''); setWarnings([]); setProjectNotes([]); setDuplicateFile(null)
    try {
      const res = await api.uploadLabData(file, {
        force,
        // Upload (byte transfer) reaching 100% doesn't mean the server is done --
        // openpyxl parsing happens AFTER all bytes arrive, so that's shown as a
        // separate "Processing..." phase rather than pretending progress is 100%
        // the whole time it's actually parsing.
        onProgress: (pct) => { setProgress(pct); if (pct >= 100) setPhase('processing') },
      })
      setWarnings(res.warnings || [])
      setProjectNotes(res.project_notes || [])
      setPhase('done')
      await load()
    } catch (e: any) {
      if (e.status === 409) { setDuplicateFile(file) } else { setError(e.message) }
      setPhase('idle')
    }
  }

  return (
    <div className="p-6 md:p-8 max-w-4xl">
      <h1 className="font-display text-xl font-semibold text-slate-50 mb-1 flex items-center gap-2">
        <FlaskConical size={20} className="text-violet-400" /> Lab Data Import
      </h1>
      <p className="text-sm text-slate-400 mb-6">
        Download the template, fill in your borehole lab/field data, then upload it here. This becomes the
        shared "Borehole Profile" that calculators can pull soil parameters from — no more re-typing the
        same numbers into every calculator.
      </p>

      <div className="glass p-5 mb-5">
        <div className="flex flex-col sm:flex-row gap-3">
          <button onClick={() => api.downloadLabDataTemplate()} className="gm-btn-secondary flex items-center justify-center gap-2 flex-1">
            <Download size={15} /> Download Template
          </button>
          <label className={`gm-btn-primary flex items-center justify-center gap-2 flex-1 ${phase === 'idle' ? 'cursor-pointer' : 'opacity-70 pointer-events-none'}`}>
            {phase === 'uploading' && <><Loader2 size={15} className="animate-spin" /> Uploading... {progress}%</>}
            {phase === 'processing' && <><Loader2 size={15} className="animate-spin" /> Processing file...</>}
            {(phase === 'idle' || phase === 'done') && <><Upload size={15} /> Upload Filled Sheet</>}
            <input type="file" accept=".xlsx,.xlsm" className="hidden" disabled={phase !== 'idle' && phase !== 'done'}
                   onChange={(e) => e.target.files && handleUpload(e.target.files[0])} />
          </label>
        </div>
        {phase === 'uploading' && (
          <div className="mt-3 h-1.5 rounded-full bg-white/[0.06] overflow-hidden">
            <div className="h-full bg-violet-500 transition-all duration-150" style={{ width: `${progress}%` }} />
          </div>
        )}
        <p className="text-xs text-slate-500 mt-3">
          One row per soil layer. Repeat Borehole ID, Project Name, and Water Table Depth on every row for
          that borehole — the "Instructions" tab in the template explains this.
        </p>
      </div>

      {duplicateFile && (
        <div className="glass p-4 mb-5 border-amber-500/30 text-sm">
          <div className="text-amber-400 flex items-center gap-2 mb-2 font-medium"><AlertTriangle size={15} /> This exact file was already uploaded</div>
          <p className="text-xs text-slate-400 mb-3">If this is intentional (e.g. a deliberate re-import), you can upload it again anyway.</p>
          <div className="flex gap-2">
            <button onClick={() => handleUpload(duplicateFile, true)} className="gm-btn-secondary text-xs">Upload anyway</button>
            <button onClick={() => setDuplicateFile(null)} className="gm-btn-icon text-xs px-3">Cancel</button>
          </div>
        </div>
      )}

      {error && (
        <div className="glass p-4 mb-5 border-rose-500/30 text-sm text-rose-400 flex items-start gap-2">
          <AlertTriangle size={16} className="shrink-0 mt-0.5" /> {error}
        </div>
      )}

      {/* Automation fix (3 Sep 2026): project_notes is deliberately shown
          separately from the amber "some rows had issues" box below --
          "created new project X" / "linked to existing project X" is
          confirmation that automation worked, not a problem, so it gets a
          calmer, distinct treatment (violet, matching this page's own
          accent color) rather than looking like something went wrong. */}
      {projectNotes.length > 0 && (
        <div className="glass p-4 mb-5 border-violet-500/30 text-sm">
          <div className="text-violet-400 flex items-center gap-2 mb-2 font-medium"><FlaskConical size={15} /> Project linking</div>
          <ul className="text-xs text-slate-400 space-y-1 list-disc list-inside">
            {projectNotes.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}

      {warnings.length > 0 && (
        <div className="glass p-4 mb-5 text-sm">
          <div className="text-amber-400 flex items-center gap-2 mb-2 font-medium"><AlertTriangle size={15} /> Some rows had issues</div>
          <ul className="text-xs text-slate-400 space-y-1 list-disc list-inside">
            {warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </div>
      )}

      <div className="space-y-3">
        {boreholes.map((bh) => (
          <motion.div key={bh.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="glass p-4">
            <div className="flex items-center justify-between">
              <button onClick={() => setExpanded(expanded === bh.id ? null : bh.id)} className="flex items-center gap-2 text-left flex-1">
                {expanded === bh.id ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                <div>
                  <div className="text-sm font-medium text-slate-100">{bh.borehole_id}</div>
                  <div className="text-xs text-slate-500">
                    {bh.project_name || 'No project name'} · {bh.layers.length} layer(s)
                    {bh.water_table_depth_m != null && ` · Water table ${bh.water_table_depth_m}m`}
                    {(bh.easting != null || bh.northing != null) && ` · E:${bh.easting ?? '—'} N:${bh.northing ?? '—'}`}
                    {bh.rl_m != null && ` · RL:${bh.rl_m}`}
                    {bh.date_of_boring && ` · ${bh.date_of_boring}`}
                  </div>
                </div>
              </button>
              <button onClick={() => api.deleteBorehole(bh.id).then(load)} className="gm-btn-icon hover:!text-rose-400"><Trash2 size={14} /></button>
            </div>

            {expanded === bh.id && (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-slate-500 border-b border-white/10">
                      <th className="text-left py-1.5 pr-3">Depth (m)</th>
                  <th className="text-left py-1.5 pr-3">Sample</th>
                      <th className="text-left py-1.5 pr-3">Description</th>
                      <th className="text-left py-1.5 pr-3">Class</th>
                      <th className="text-left py-1.5 pr-3">N</th>
                      <th className="text-left py-1.5 pr-3">γ (t/m³)</th>
                      <th className="text-left py-1.5 pr-3">C (t/m²)</th>
                      <th className="text-left py-1.5 pr-3">φ (°)</th>
                  <th className="text-left py-1.5 pr-3">Cc</th>
                      <th className="text-left py-1.5 pr-3">e0 (Void ratio)</th>
                      <th className="text-left py-1.5 pr-3">Rock Grade</th>
                      <th className="text-left py-1.5 pr-3">Core Rec. %</th>
                      <th className="text-left py-1.5 pr-3">RQD %</th>
                      <th className="text-left py-1.5 pr-3">UCS (kg/cm²)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bh.layers.map((l: any) => (
                      <tr key={l.id} className="border-b border-white/5">
                        <td className="py-1.5 pr-3 text-slate-300">{l.from_m}–{l.to_m}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.sample_type || l.sample_id ? `${l.sample_type ?? ''} ${l.sample_id ?? ''}`.trim() : '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.description || '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.classification || '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.n_value ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.bulk_density_t_m3 ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.cohesion_t_m2 ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.friction_angle_deg ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.compression_index_cc ?? '—'}</td>
                        <td className={`py-1.5 pr-3 ${l.initial_void_ratio_e0 == null && (l.classification || '').toUpperCase().match(/^[CM]/) ? 'text-amber-400' : 'text-slate-300'}`}>
                          {l.initial_void_ratio_e0 ?? (
                            (l.classification || '').toUpperCase().match(/^[CM]/)
                              ? <span title="Clay/silt layer with no void ratio -- Batch Analysis will estimate this from Gs/moisture/density if available, or error if not">— (missing)</span>
                              : '—'
                          )}
                        </td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.weathering_grade || '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.core_recovery_pct ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.rqd_pct ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-300">{l.ucs_kg_cm2 ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </motion.div>
        ))}
        {boreholes.length === 0 && (
          <div className="glass p-8 text-center text-sm text-slate-500">No borehole profiles imported yet.</div>
        )}
      </div>

      <div className="glass p-4 mt-5 text-xs text-slate-500">
        <span className="text-violet-400 font-medium">What's next: </span>
        {/* Automation fix (3 Sep 2026, "lab sheet -> report" pipeline
            diagnosis): this used to say "these saved profiles will feed
            directly into the Calculators... and a batch runner... coming
            in the next update" -- actively wrong and misleading, since
            both already exist and have for a long time (Calculators/Batch
            Analysis auto-fill from any uploaded borehole today, no
            project link needed at all). Left uncorrected, this told every
            person landing on this page that a working feature wasn't
            ready yet. Replaced with what's actually true right now, plus
            the one manual step this upload doesn't (and, per its own
            "no project name in the sheet" case, sometimes still can't)
            do automatically. */}
        these saved profiles already feed straight into <a href="#/batch-analysis" className="text-violet-400 hover:underline">Batch Analysis</a> and
        the individual <a href="#/calculators" className="text-violet-400 hover:underline">Calculators</a> — pick a borehole there and its soil layers
        auto-fill, no re-typing needed. If the sheet had a Project Name, this borehole is now
        linked to that project automatically (see the note above if it wasn't, or if it landed
        under the wrong project — Projects → open project → unlink/relink fixes that).
      </div>
    </div>
  )
}
