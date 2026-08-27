import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  FileBarChart, Loader2, Download, CheckCircle2, AlertTriangle, ChevronDown, ChevronUp, RefreshCw,
} from 'lucide-react'
import { api } from '../api/client'

// Automated Geotechnical Report Generator -- Step 14 (26 Aug 2026). Pick a
// Project, preview every section the backend already assembled from stored
// data (app/services/report_generator.py -- nothing here is recalculated),
// then export. See that module's docstring for exactly what's reused vs new.

const SECTION_LABELS: Record<string, string> = {
  project_information: '1. Project Information',
  site_investigation_details: '2. Site / Investigation Details',
  borehole_summary: '3. Borehole Summary',
  borehole_soil_profiles: '4. Borehole / Soil Profiles',
  groundwater: '5. Groundwater Information',
  lab_test_summary: '6. Laboratory Test Summary',
  engineering_interpretation: '7. Soil / Rock Engineering Interpretation',
  foundation_calculations: '8. Foundation Calculations and Results',
  advanced_analysis: '9. Advanced Analysis Results',
  batch_analysis_summary: '10. Batch Analysis Summary',
  code_references: '11. Code / Reference Citations',
  engineering_conclusions: '12. Engineering Conclusions',
  warnings_and_limitations: '13. Warnings and Limitations',
  annexure: '14. Annexure / Data References',
}
const SECTION_ORDER = Object.keys(SECTION_LABELS)

// Calculator types with no stored borehole/project link (see
// report_generator.py's NOT_AUTO_LINKABLE_TYPES) -- these are the only ones
// worth offering for manual inclusion; every other type already gets
// auto-linked, so listing them again here would just be noise.
const MANUAL_ONLY_TYPES = new Set(['rock_bearing_capacity', 'retaining_wall_stability', 'ground_improvement', 'rock_socket_pile'])

export default function ProjectReportGenerator() {
  const [searchParams] = useSearchParams()
  const [projects, setProjects] = useState<any[]>([])
  const [projectId, setProjectId] = useState(searchParams.get('project') || '')
  const [structured, setStructured] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [expanded, setExpanded] = useState<Set<string>>(new Set(['project_information', 'foundation_calculations']))

  const [manualCandidates, setManualCandidates] = useState<any[]>([])
  const [manualSelected, setManualSelected] = useState<Set<string>>(new Set())
  const [format, setFormat] = useState<'docx' | 'pdf'>('docx')
  const [includeAi, setIncludeAi] = useState(true)
  const [exporting, setExporting] = useState(false)

  useEffect(() => { api.listProjects().then(setProjects).catch(() => {}) }, [])

  async function loadReport(id: string) {
    if (!id) return
    setLoading(true); setError(''); setStructured(null)
    try {
      const [report, history] = await Promise.all([
        api.getStructuredProjectReport(id),
        api.calculationHistory(undefined, 200).catch(() => []),
      ])
      setStructured(report)
      setManualCandidates(history.filter((h: any) => MANUAL_ONLY_TYPES.has(h.calculator_type)))
      setManualSelected(new Set())
    } catch (e: any) {
      setError(e.message || 'Could not load the report for this project.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { if (projectId) loadReport(projectId) }, [projectId])

  function toggleSection(key: string) {
    setExpanded((s) => { const n = new Set(s); n.has(key) ? n.delete(key) : n.add(key); return n })
  }
  function toggleManual(id: string) {
    setManualSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  }

  async function exportReport() {
    if (!projectId) return
    setExporting(true); setError('')
    try {
      const blob = await api.exportProjectReport(projectId, {
        format, extra_calc_log_ids: Array.from(manualSelected), include_ai_conclusion: includeAi,
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = `raahigeo_project_report_${projectId}.${format}`; a.click()
      URL.revokeObjectURL(url)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="p-6 md:p-8 max-w-4xl">
      <h1 className="font-display text-xl font-semibold text-slate-50 mb-1 flex items-center gap-2">
        <FileBarChart size={20} className="text-violet-400" /> Automated Geotechnical Report Generator
      </h1>
      <p className="text-sm text-slate-400 mb-6">
        Pick a Project and build a structured report from data already stored in RaahiGeo -- investigation
        details, soil/rock interpretation, and every calculation already run. Nothing is recalculated here;
        missing data is clearly marked, never invented.
      </p>

      <div className="glass p-4 mb-6">
        <label className="text-xs text-slate-400 mb-1 block">Project</label>
        <select className="gm-input w-full" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
          <option value="">Select a project...</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}{p.client ? ` -- ${p.client}` : ''}</option>)}
        </select>
      </div>

      {error && <div className="glass p-3 mb-4 text-sm text-rose-400 flex items-center gap-2"><AlertTriangle size={14} /> {error}</div>}

      {loading && <div className="text-sm text-slate-500 flex items-center gap-2 mb-4"><Loader2 size={14} className="animate-spin" /> Loading structured report...</div>}

      {structured && (
        <>
          <div className="flex items-center justify-between mb-3">
            <div className="text-sm text-slate-300">Preview -- <span className="text-slate-100 font-medium">{structured.project_name}</span></div>
            <button onClick={() => loadReport(projectId)} className="text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1">
              <RefreshCw size={12} /> Refresh
            </button>
          </div>

          <div className="space-y-2 mb-6">
            {SECTION_ORDER.map((key) => {
              const sec = structured.sections[key]
              if (!sec) return null
              const isOpen = expanded.has(key)
              return (
                <div key={key} className="glass overflow-hidden">
                  <button onClick={() => toggleSection(key)} className="w-full flex items-center justify-between px-4 py-2.5 text-sm">
                    <span className="flex items-center gap-2 text-slate-200">
                      {sec.available
                        ? <CheckCircle2 size={14} className="text-emerald-400 shrink-0" />
                        : <AlertTriangle size={14} className="text-slate-600 shrink-0" />}
                      {SECTION_LABELS[key]}
                    </span>
                    {isOpen ? <ChevronUp size={14} className="text-slate-500" /> : <ChevronDown size={14} className="text-slate-500" />}
                  </button>
                  {isOpen && (
                    <div className="px-4 pb-3 text-xs text-slate-400">
                      {sec.available ? <SectionPreview sectionKey={key} sec={sec} /> : <span>{sec.note || 'Not available.'}</span>}
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          {manualCandidates.length > 0 && (
            <div className="glass p-4 mb-6">
              <div className="text-sm text-slate-300 mb-1">Add calculations manually</div>
              <p className="text-xs text-slate-500 mb-3">
                Rock Bearing Capacity, Retaining Wall, Ground Improvement, and Rock-Socketed Pile runs take
                standalone inputs with no stored Project/Borehole link, so they can't be auto-detected -- pick
                any that belong in this report.
              </p>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {manualCandidates.map((h) => (
                  <label key={h.id} className="flex items-start gap-2 text-xs text-slate-300 px-2 py-1.5 rounded hover:bg-white/[0.05] cursor-pointer">
                    <input type="checkbox" className="mt-0.5" checked={manualSelected.has(h.id)} onChange={() => toggleManual(h.id)} />
                    <span>{h.calculator_title} -- {new Date(h.created_at).toLocaleString()} -- {h.headline}</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          <div className="glass p-4 mb-6">
            <div className="flex flex-wrap items-center gap-4">
              <div>
                <label className="text-xs text-slate-400 mb-1 block">Export format</label>
                <select className="gm-input" value={format} onChange={(e) => setFormat(e.target.value as 'docx' | 'pdf')}>
                  <option value="docx">Word (.docx) -- full detail</option>
                  <option value="pdf">PDF -- simpler layout</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-sm text-slate-300 mt-4">
                <input type="checkbox" checked={includeAi} onChange={(e) => setIncludeAi(e.target.checked)} />
                Write an AI engineering-conclusion summary
              </label>
            </div>
          </div>

          <button onClick={exportReport} disabled={exporting} className="gm-btn-primary flex items-center gap-2">
            {exporting ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
            Generate & Download Report
          </button>
        </>
      )}
    </div>
  )
}

function SectionPreview({ sectionKey, sec }: { sectionKey: string; sec: any }) {
  switch (sectionKey) {
    case 'project_information': {
      const p = sec.data
      return <div>{p.client && <div>Client: {p.client}</div>}{p.location && <div>Location: {p.location}</div>}{p.project_code && <div>Code: {p.project_code}</div>}</div>
    }
    case 'site_investigation_details':
      return <div>{sec.data.total_boreholes} borehole(s), {sec.data.layer_summary.total_layers} layer(s) ({sec.data.layer_summary.soil_layers} soil / {sec.data.layer_summary.rock_layers} rock)</div>
    case 'borehole_summary':
      return <div>{sec.data.map((b: any) => <div key={b.id}>{b.borehole_id} -- {b.layer_count} layers, max depth {b.max_depth_m ?? '-'}m</div>)}</div>
    case 'borehole_soil_profiles':
      return <div>{Object.keys(sec.data).map((id) => <div key={id}>{id}: {sec.data[id].layers.length} layer(s) recorded</div>)}</div>
    case 'groundwater':
      return <div>{sec.data.per_borehole.map((g: any) => <div key={g.borehole_id}>{g.borehole_id}: {g.water_table_depth_m != null ? `${g.water_table_depth_m}m` : 'not recorded'}</div>)}</div>
    case 'lab_test_summary':
      return <div className="grid grid-cols-2 gap-x-4">{Object.values(sec.data).map((v: any, i: number) => <div key={i}>{v.label}: {v.layers_with_data}/{v.total_layers}</div>)}</div>
    case 'engineering_interpretation':
      return <div>{Object.entries(sec.data).map(([bh, d]: [string, any]) => <div key={bh} className="mb-1"><span className="text-slate-300">{bh}:</span> {d.layer_summaries.length} layer(s) interpreted{d.layers_with_insufficient_data ? `, ${d.layers_with_insufficient_data} flagged` : ''}</div>)}</div>
    case 'foundation_calculations':
    case 'advanced_analysis':
    case 'batch_analysis_summary':
      return <div>{sec.items.map((e: any) => <div key={e.id} className="mb-1">{e.calculator_type} -- {e.created_at ? new Date(e.created_at).toLocaleString() : ''} <span className="text-slate-600">({e.linked_via})</span></div>)}</div>
    case 'code_references':
      return <div>{sec.data.map((r: any, i: number) => <div key={i}>{r.code_name} -- {r.verified_in_knowledge_base ? 'verified in Knowledge Base' : 'not indexed'}</div>)}</div>
    case 'warnings_and_limitations': {
      const w = sec.data
      const total = w.data_quality_warnings.length + w.calculation_warnings.length
      return <div>{total} warning(s) recorded{w.layers_with_insufficient_interpretation_data ? `, ${w.layers_with_insufficient_interpretation_data} layer(s) with insufficient interpretation data` : ''}.</div>
    }
    case 'annexure':
      return <div>{sec.data.calculation_log_ids_included.length} calculation(s) referenced, {sec.data.boreholes.length} borehole source file(s).</div>
    default:
      return null
  }
}
