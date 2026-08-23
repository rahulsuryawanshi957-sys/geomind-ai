import { useEffect, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import {
  ArrowLeft, Building2, MapPin, Hash, Layers3, Link2, X, Trash2,
  FileText, Calculator, FileBarChart, Construction,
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

  async function load() {
    if (!id) return
    setLoading(true)
    try {
      setProject(await api.getProject(id))
    } catch (e: any) {
      setError(e.message || 'Could not load this project.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [id])

  async function unlink(boreholeId: string) {
    if (!id) return
    await api.unlinkBoreholeFromProject(id, boreholeId)
    load()
  }

  async function deleteProject() {
    if (!id || !project) return
    if (!confirm(`Delete project "${project.name}"? Linked boreholes will NOT be deleted, only unlinked.`)) return
    await api.deleteProject(id)
    navigate('/projects')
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

      {/* Documents / Calculations / Reports -- placeholders, per Step 4 scope
          (full project-scoped modules for these aren't built yet; only
          Boreholes/Lab Data are really linked so far). */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <PlaceholderCard icon={FileText} title="Documents" note="Project-scoped documents — coming soon." />
        <PlaceholderCard icon={Calculator} title="Calculations" note="Project-scoped calculation history — coming soon." />
        <PlaceholderCard icon={FileBarChart} title="Reports" note="Project-scoped reports — coming soon." />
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

function LinkBoreholeModal({ projectId, onClose, onLinked }: { projectId: string; onClose: () => void; onLinked: () => void }) {
  const [unassigned, setUnassigned] = useState<Borehole[]>([])
  const [loading, setLoading] = useState(true)
  const [linkingId, setLinkingId] = useState<string | null>(null)

  useEffect(() => {
    api.listBoreholes({ unassigned: true }).then(setUnassigned).finally(() => setLoading(false))
  }, [])

  async function link(boreholeId: string) {
    setLinkingId(boreholeId)
    try {
      await api.linkBoreholeToProject(projectId, boreholeId)
      onLinked()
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
