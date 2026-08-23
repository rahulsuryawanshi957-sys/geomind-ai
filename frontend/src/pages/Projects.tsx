import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FolderKanban, Plus, X, Layers3, Building2, MapPin } from 'lucide-react'
import { api } from '../api/client'

type Project = {
  id: string
  name: string
  client?: string | null
  location?: string | null
  project_code?: string | null
  description?: string | null
  created_at: string
  updated_at: string
  borehole_count: number
}

export default function Projects() {
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    try {
      setProjects(await api.listProjects())
    } catch (e: any) {
      setError(e.message || 'Could not load projects.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  return (
    <div className="p-6 md:p-8 max-w-5xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="font-display text-xl font-semibold text-slate-50 flex items-center gap-2">
          <FolderKanban size={20} className="text-violet-400" /> Projects
        </h1>
        <button className="gm-btn-primary flex items-center gap-1.5" onClick={() => setShowForm(true)}>
          <Plus size={16} /> New Project
        </button>
      </div>

      {error && <div className="glass px-4 py-3 mb-4 text-sm text-rose-400">{error}</div>}

      {loading ? (
        <div className="text-sm text-slate-500">Loading projects...</div>
      ) : projects.length === 0 ? (
        <div className="glass p-8 text-center">
          <div className="w-12 h-12 rounded-2xl bg-violet-500/10 flex items-center justify-center mx-auto mb-4">
            <FolderKanban size={22} className="text-violet-400" />
          </div>
          <h2 className="font-display text-lg text-slate-100 mb-1.5">No projects yet</h2>
          <p className="text-sm text-slate-400 mb-6">Create your first project to start linking boreholes and lab data to a site/client.</p>
          <button className="gm-btn-primary" onClick={() => setShowForm(true)}>Create a project</button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p) => (
            <Link key={p.id} to={`/projects/${p.id}`} className="glass glass-hover p-5 block">
              <div className="flex items-start justify-between mb-2">
                <h3 className="font-display text-base text-slate-100 truncate">{p.name}</h3>
                {p.project_code && <span className="gm-badge bg-white/[0.06] text-slate-400 shrink-0 ml-2">{p.project_code}</span>}
              </div>
              {p.client && (
                <div className="flex items-center gap-1.5 text-xs text-slate-400 mb-1">
                  <Building2 size={12} /> {p.client}
                </div>
              )}
              {p.location && (
                <div className="flex items-center gap-1.5 text-xs text-slate-400 mb-3">
                  <MapPin size={12} /> {p.location}
                </div>
              )}
              <div className="flex items-center gap-1.5 text-xs text-slate-500 mt-2">
                <Layers3 size={12} /> {p.borehole_count} borehole{p.borehole_count === 1 ? '' : 's'} linked
              </div>
            </Link>
          ))}
        </div>
      )}

      {showForm && <NewProjectModal onClose={() => setShowForm(false)} onCreated={() => { setShowForm(false); load() }} />}
    </div>
  )
}

function NewProjectModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [name, setName] = useState('')
  const [client, setClient] = useState('')
  const [location, setLocation] = useState('')
  const [projectCode, setProjectCode] = useState('')
  const [description, setDescription] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit() {
    if (!name.trim()) { setError('Project name is required.'); return }
    setSaving(true)
    setError(null)
    try {
      await api.createProject({
        name: name.trim(),
        client: client.trim() || undefined,
        location: location.trim() || undefined,
        project_code: projectCode.trim() || undefined,
        description: description.trim() || undefined,
      })
      onCreated()
    } catch (e: any) {
      setError(e.message || 'Could not create the project.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div className="glass relative w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-display text-lg text-slate-100">New Project</h2>
          <button onClick={onClose} className="gm-btn-icon"><X size={16} /></button>
        </div>
        <div className="space-y-3">
          <div>
            <label className="text-xs text-slate-400 mb-1 block">Project name *</label>
            <input className="gm-input w-full" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. NH-44 Bridge Foundation" autoFocus />
          </div>
          <div>
            <label className="text-xs text-slate-400 mb-1 block">Client</label>
            <input className="gm-input w-full" value={client} onChange={(e) => setClient(e.target.value)} placeholder="e.g. NHAI" />
          </div>
          <div>
            <label className="text-xs text-slate-400 mb-1 block">Location</label>
            <input className="gm-input w-full" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Nagpur, Maharashtra" />
          </div>
          <div>
            <label className="text-xs text-slate-400 mb-1 block">Project ID / number</label>
            <input className="gm-input w-full" value={projectCode} onChange={(e) => setProjectCode(e.target.value)} placeholder="e.g. RG-2026-014" />
          </div>
          <div>
            <label className="text-xs text-slate-400 mb-1 block">Description</label>
            <textarea className="gm-input w-full" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional notes about this project" />
          </div>
          {error && <div className="text-sm text-rose-400">{error}</div>}
        </div>
        <div className="flex justify-end gap-2 mt-5">
          <button className="gm-btn-secondary" onClick={onClose}>Cancel</button>
          <button className="gm-btn-primary" onClick={submit} disabled={saving}>{saving ? 'Creating...' : 'Create Project'}</button>
        </div>
      </div>
    </div>
  )
}
