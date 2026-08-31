import { useEffect, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import {
  ArrowLeft, Building2, MapPin, Hash, Layers3, Link2, X, Trash2,
  FileText, Calculator, FileBarChart, Construction, LayoutDashboard,
  Droplets, FlaskConical, ChevronDown, ChevronUp, AlertTriangle, ArrowRight,
} from 'lucide-react'
import { api } from '../api/client'

type SoilLayer = { id: string; from_m: number; to_m: number; classification?: string | null }
type Borehole = { id: string; borehole_id: string; water_table_depth_m?: number | null; created_at: string; layers: SoilLayer[] }
type ProjectDetail = {
  id: string
  name: string
  client?: string | null
  location?: string | null
  project_code?: string | null
  description?: string | null
  created_at: string
  borehole_count: number
  boreholes: Borehole[]
}

export default function ProjectDashboard() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [project, setProject] = useState<ProjectDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showLinkPicker, setShowLinkPicker] = useState(false)

  // Step 7 (23 Aug 2026) -- Investigation Dashboard. Own endpoint/state,
  // loaded alongside the project itself but never mixed into `project`'s
  // shape -- purely additive, read-only.
  const [dash, setDash] = useState<any>(null)
  const [dashError, setDashError] = useState<string | null>(null)
  const [warningsExpanded, setWarningsExpanded] = useState(false)

  async function load() {
    if (!id) return
    setLoading(true)
    try {
      setProject(await api.getProject(id))
      try {
        setDash(await api.getInvestigationDashboard(id))
        setDashError(null)
      } catch (e: any) {
        setDashError(e.message || 'Could not load the investigation dashboard.')
      }
    } catch (e: any) {
      setError(e.message || 'Could not load this project.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [id])

  // Step 18 (30 Aug 2026) hardening: unlink/delete previously had no
  // try/catch -- a failed request did nothing visible (button click
  // appeared to silently no-op). Now surfaces the real error. No
  // link/unlink/delete logic changed.
  async function unlink(boreholeId: string) {
    if (!id) return
    try {
      await api.unlinkBoreholeFromProject(id, boreholeId)
      load()
    } catch (e: any) {
      alert(`Couldn't unlink: ${e?.message || 'Unknown error. Please try again.'}`)
    }
  }

  async function deleteProject() {
    if (!id || !project) return
    if (!confirm(`Delete project "${project.name}"? Linked boreholes will NOT be deleted, only unlinked.`)) return
    try {
      await api.deleteProject(id)
      navigate('/projects')
    } catch (e: any) {
      alert(`Couldn't delete project: ${e?.message || 'Unknown error. Please try again.'}`)
    }
  }

  if (loading) return <div className="p-6 md:p-8 text-sm text-slate-500">Loading project...</div>
  if (error) return <div className="p-6 md:p-8 text-sm text-rose-400">{error}</div>
  if (!project) return null

  return (
    <div className="p-6 md:p-8 max-w-5xl">
      <Link to="/projects" className="text-sm text-slate-400 hover:text-slate-200 flex items-center gap-1.5 mb-4">
        <ArrowLeft size={14} /> All Projects
      </Link>

      <div className="glass p-6 mb-6">
        <div className="flex items-start justify-between">
          <div>
            <h1 className="font-display text-xl font-semibold text-slate-50 mb-2">{project.name}</h1>
            <div className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-slate-400">
              {project.client && <span className="flex items-center gap-1.5"><Building2 size={14} /> {project.client}</span>}
              {project.location && <span className="flex items-center gap-1.5"><MapPin size={14} /> {project.location}</span>}
              {project.project_code && <span className="flex items-center gap-1.5"><Hash size={14} /> {project.project_code}</span>}
            </div>
            {project.description && <p className="text-sm text-slate-400 mt-3 max-w-2xl">{project.description}</p>}
          </div>
          <button onClick={deleteProject} className="gm-btn-icon text-slate-500 hover:text-rose-400" title="Delete project">
            <Trash2 size={16} />
          </button>
        </div>
      </div>

      {/* Step 7 (23 Aug 2026) -- Investigation Dashboard. Read-only rollup of
          this project's linked boreholes: reuses Step 5's data-quality
          checks and Step 6's interpretation engine (see
          app/services/investigation_dashboard.py) -- no new design
          calculations here, purely a summary/read view. */}
      <div className="flex items-center gap-2 mb-3">
        <LayoutDashboard size={16} className="text-sky-400" />
        <h2 className="font-display text-base text-slate-100">Investigation Dashboard</h2>
      </div>

      {dashError && (
        <div className="glass p-3 mb-6 text-sm text-rose-400 flex items-center gap-2">
          <AlertTriangle size={14} className="shrink-0" /> {dashError}
        </div>
      )}

      {dash && (
        <div className="mb-8 space-y-4">
          {/* Top stat row */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <StatCard label="Boreholes" value={dash.total_boreholes} />
            <StatCard label="Total layers" value={dash.layer_summary.total_layers} sub={`${dash.layer_summary.soil_layers} soil / ${dash.layer_summary.rock_layers} rock`} />
            <StatCard
              label="Interpreted"
              value={`${dash.interpretation_status.layers_interpreted}/${dash.interpretation_status.total_layers}`}
              sub={dash.interpretation_status.layers_flagged_insufficient_data > 0 ? `${dash.interpretation_status.layers_flagged_insufficient_data} flagged` : 'all complete'}
              warn={dash.interpretation_status.layers_flagged_insufficient_data > 0}
            />
            <StatCard
              label="Data-quality warnings"
              value={dash.data_quality_warnings.length}
              warn={dash.data_quality_warnings.length > 0}
            />
          </div>

          {/* Borehole locations / details */}
          <div className="glass p-4">
            <div className="text-sm text-slate-300 mb-3 flex items-center gap-1.5"><MapPin size={14} className="text-violet-400" /> Borehole locations & details</div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-white/5">
                    <th className="text-left font-normal py-1.5 pr-3">Borehole</th>
                    <th className="text-left font-normal py-1.5 pr-3">Easting</th>
                    <th className="text-left font-normal py-1.5 pr-3">Northing</th>
                    <th className="text-left font-normal py-1.5 pr-3">RL (m)</th>
                    <th className="text-left font-normal py-1.5 pr-3">Date of boring</th>
                    <th className="text-left font-normal py-1.5 pr-3">Water table</th>
                    <th className="text-left font-normal py-1.5 pr-3">Layers</th>
                    <th className="text-left font-normal py-1.5">Max depth</th>
                  </tr>
                </thead>
                <tbody>
                  {dash.borehole_locations.map((b: any) => (
                    <tr key={b.id} className="border-b border-white/5 last:border-0">
                      <td className="py-1.5 pr-3 text-slate-200">
                        <Link to={`/projects/${id}/boreholes/${b.id}`} className="hover:underline">{b.borehole_id}</Link>
                      </td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.easting ?? '—'}</td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.northing ?? '—'}</td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.rl_m ?? '—'}</td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.date_of_boring ?? '—'}</td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.water_table_depth_m != null ? `${b.water_table_depth_m}m` : <span className="text-amber-400">missing</span>}</td>
                      <td className="py-1.5 pr-3 text-slate-400">{b.layer_count}</td>
                      <td className="py-1.5 text-slate-400">{b.max_depth_m != null ? `${b.max_depth_m}m` : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Groundwater */}
          <div className="glass p-4">
            <div className="text-sm text-slate-300 mb-2 flex items-center gap-1.5"><Droplets size={14} className="text-sky-400" /> Groundwater</div>
            {dash.groundwater.boreholes_missing_water_table.length === 0 ? (
              <div className="text-xs text-slate-500">Water table depth recorded for every borehole.</div>
            ) : (
              <div className="text-xs text-amber-400">
                Water table depth missing for: {dash.groundwater.boreholes_missing_water_table.join(', ')}
              </div>
            )}
          </div>

          {/* Lab data availability */}
          <div className="glass p-4">
            <div className="text-sm text-slate-300 mb-3 flex items-center gap-1.5"><FlaskConical size={14} className="text-amber-400" /> Available laboratory data</div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-1.5 text-xs">
              {Object.entries(dash.lab_data_availability).map(([key, v]: [string, any]) => (
                <div key={key} className="flex items-center justify-between text-slate-400">
                  <span>{v.label}</span>
                  <span className={v.layers_with_data === 0 ? 'text-slate-600' : 'text-slate-300'}>{v.layers_with_data}/{v.total_layers}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Data quality warnings */}
          {dash.data_quality_warnings.length > 0 && (
            <div className="glass p-4">
              <button className="w-full flex items-center justify-between text-sm text-slate-300" onClick={() => setWarningsExpanded(!warningsExpanded)}>
                <span className="flex items-center gap-1.5"><AlertTriangle size={14} className="text-amber-400" /> Data-quality warnings ({dash.data_quality_warnings.length})</span>
                {warningsExpanded ? <ChevronUp size={14} className="text-slate-500" /> : <ChevronDown size={14} className="text-slate-500" />}
              </button>
              {warningsExpanded && (
                <div className="mt-3 space-y-1 max-h-72 overflow-y-auto text-xs text-slate-400">
                  {dash.data_quality_warnings.map((w: any, i: number) => (
                    <div key={i}>· <span className="text-slate-300">{w.borehole_id}</span>{w.layer_depth ? ` (${w.layer_depth})` : ''}: {w.issue}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <div className="flex items-center justify-between mb-3">
        <h2 className="font-display text-base text-slate-100 flex items-center gap-2">
          <Layers3 size={16} className="text-violet-400" /> Boreholes / Lab Data ({project.boreholes.length})
        </h2>
        <button className="gm-btn-secondary flex items-center gap-1.5 text-sm" onClick={() => setShowLinkPicker(true)}>
          <Link2 size={14} /> Link existing borehole
        </button>
      </div>

      {project.boreholes.length === 0 ? (
        <div className="glass p-6 text-sm text-slate-400 mb-8">
          No boreholes linked yet. Upload lab data from the Lab Data page, then link it here — or click "Link existing borehole" if it's already uploaded.
        </div>
      ) : (
        <div className="space-y-2 mb-8">
          {project.boreholes.map((bh) => (
            <div key={bh.id} className="glass px-4 py-3 flex items-center justify-between">
              <Link to={`/projects/${id}/boreholes/${bh.id}`} className="flex-1 hover:opacity-80">
                <div className="text-sm text-slate-200 font-medium">{bh.borehole_id}</div>
                <div className="text-xs text-slate-500">{bh.layers.length} layer{bh.layers.length === 1 ? '' : 's'}{bh.water_table_depth_m != null ? ` • Water table ${bh.water_table_depth_m}m` : ''}</div>
              </Link>
              <button onClick={() => unlink(bh.id)} className="text-xs text-slate-500 hover:text-rose-400 flex items-center gap-1">
                <X size={12} /> Unlink
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Documents / Calculations -- still placeholders, per Step 4 scope.
          Reports is now real (Step 14, 26 Aug 2026) -- see
          ProjectReportGenerator.tsx / app/services/report_generator.py. */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <PlaceholderCard icon={FileText} title="Documents" note="Project-scoped documents — coming soon." />
        <PlaceholderCard icon={Calculator} title="Calculations" note="Project-scoped calculation history — coming soon." />
        <Link to={`/project-report?project=${id}`} className="glass p-5 hover:bg-white/[0.04] transition-colors">
          <div className="flex items-center gap-2 mb-2">
            <FileBarChart size={16} className="text-violet-400" />
            <span className="text-sm text-slate-200">Reports</span>
            <ArrowRight size={12} className="text-slate-600 ml-auto" />
          </div>
          <p className="text-xs text-slate-500">Generate a structured geotechnical report from this project's stored data.</p>
        </Link>
      </div>

      {showLinkPicker && id && (
        <LinkBoreholeModal projectId={id} onClose={() => setShowLinkPicker(false)} onLinked={() => { setShowLinkPicker(false); load() }} />
      )}
    </div>
  )
}

function PlaceholderCard({ icon: Icon, title, note }: { icon: any; title: string; note: string }) {
  return (
    <div className="glass p-5">
      <div className="flex items-center gap-2 mb-2">
        <Icon size={16} className="text-slate-500" />
        <span className="text-sm text-slate-300">{title}</span>
        <Construction size={12} className="text-slate-600 ml-auto" />
      </div>
      <p className="text-xs text-slate-500">{note}</p>
    </div>
  )
}

function StatCard({ label, value, sub, warn }: { label: string; value: string | number; sub?: string; warn?: boolean }) {
  return (
    <div className="glass p-3.5">
      <div className="text-xs text-slate-500 mb-1">{label}</div>
      <div className={`font-display text-xl ${warn ? 'text-amber-400' : 'text-slate-100'}`}>{value}</div>
      {sub && <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>}
    </div>
  )
}

function LinkBoreholeModal({ projectId, onClose, onLinked }: { projectId: string; onClose: () => void; onLinked: () => void }) {
  const [unassigned, setUnassigned] = useState<Borehole[]>([])
  const [loading, setLoading] = useState(true)
  const [linkingId, setLinkingId] = useState<string | null>(null)

  useEffect(() => {
    api.listBoreholes({ unassigned: true }).then(setUnassigned).catch(() => setUnassigned([])).finally(() => setLoading(false))
  }, [])

  async function link(boreholeId: string) {
    setLinkingId(boreholeId)
    try {
      await api.linkBoreholeToProject(projectId, boreholeId)
      onLinked()
    } catch (e: any) {
      alert(`Couldn't link: ${e?.message || 'Unknown error. Please try again.'}`)
    } finally {
      setLinkingId(null)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div className="glass relative w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-display text-lg text-slate-100">Link existing borehole</h2>
          <button onClick={onClose} className="gm-btn-icon"><X size={16} /></button>
        </div>
        {loading ? (
          <div className="text-sm text-slate-500">Loading unassigned boreholes...</div>
        ) : unassigned.length === 0 ? (
          <div className="text-sm text-slate-400">
            No unassigned boreholes available — every uploaded borehole is already linked to a project, or none have been uploaded yet.
          </div>
        ) : (
          <div className="space-y-1.5 max-h-80 overflow-y-auto">
            {unassigned.map((bh) => (
              <div key={bh.id} className="flex items-center justify-between px-3 py-2 rounded-xl hover:bg-white/[0.05]">
                <div>
                  <div className="text-sm text-slate-200">{bh.borehole_id}</div>
                  <div className="text-xs text-slate-500">{bh.layers?.length ?? 0} layers</div>
                </div>
                <button className="gm-btn-secondary text-xs" onClick={() => link(bh.id)} disabled={linkingId === bh.id}>
                  {linkingId === bh.id ? 'Linking...' : 'Link'}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
