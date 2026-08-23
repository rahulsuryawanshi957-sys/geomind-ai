import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Pencil, Check, X, Plus, Trash2, AlertTriangle } from 'lucide-react'
import { api } from '../api/client'

type SoilLayer = Record<string, any>
type Borehole = {
  id: string
  borehole_id: string
  project_name?: string | null
  water_table_depth_m?: number | null
  easting?: number | null
  northing?: number | null
  rl_m?: number | null
  date_of_boring?: string | null
  project_number?: string | null
  layers: SoilLayer[]
}

const META_FIELDS: { key: keyof Borehole; label: string }[] = [
  { key: 'borehole_id', label: 'Borehole ID' },
  { key: 'water_table_depth_m', label: 'Water Table Depth (m)' },
  { key: 'easting', label: 'Easting' },
  { key: 'northing', label: 'Northing' },
  { key: 'rl_m', label: 'RL (m)' },
  { key: 'date_of_boring', label: 'Date of Boring' },
  { key: 'project_number', label: 'Project No.' },
]

const LAYER_FIELDS: { key: string; label: string }[] = [
  { key: 'from_m', label: 'From (m)' },
  { key: 'to_m', label: 'To (m)' },
  { key: 'classification', label: 'Class' },
  { key: 'sample_type', label: 'Sample Type' },
  { key: 'sample_id', label: 'Sample ID' },
  { key: 'n_value', label: 'N' },
  { key: 'bulk_density_t_m3', label: 'γ (t/m³)' },
  { key: 'specific_gravity', label: 'Gs' },
  { key: 'moisture_content_pct', label: 'Moisture (%)' },
  { key: 'cohesion_t_m2', label: 'C (t/m²)' },
  { key: 'friction_angle_deg', label: 'φ (°)' },
  { key: 'compression_index_cc', label: 'Cc' },
  { key: 'initial_void_ratio_e0', label: 'e0' },
  { key: 'fines_content_pct', label: 'Fines (%)' },
  { key: 'rock_type', label: 'Rock Type' },
  { key: 'weathering_grade', label: 'Weathering' },
  { key: 'core_recovery_pct', label: 'Core Rec. %' },
  { key: 'rqd_pct', label: 'RQD %' },
  { key: 'ucs_kg_cm2', label: 'UCS (kg/cm²)' },
]

const NUMERIC_FIELDS = new Set([
  'water_table_depth_m', 'easting', 'northing', 'rl_m', 'from_m', 'to_m', 'n_value',
  'bulk_density_t_m3', 'specific_gravity', 'moisture_content_pct', 'cohesion_t_m2',
  'friction_angle_deg', 'compression_index_cc', 'initial_void_ratio_e0', 'fines_content_pct',
  'core_recovery_pct', 'rqd_pct', 'ucs_kg_cm2',
])

function coerce(key: string, raw: string): any {
  if (raw === '') return null
  return NUMERIC_FIELDS.has(key) ? (isNaN(parseFloat(raw)) ? null : parseFloat(raw)) : raw
}

export default function ProjectBoreholeDetail() {
  const { projectId, boreholeId } = useParams<{ projectId: string; boreholeId: string }>()
  const [bh, setBh] = useState<Borehole | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [editingMeta, setEditingMeta] = useState(false)
  const [metaDraft, setMetaDraft] = useState<Record<string, any>>({})
  const [editingLayerId, setEditingLayerId] = useState<string | null>(null)
  const [layerDraft, setLayerDraft] = useState<Record<string, any>>({})
  const [addingLayer, setAddingLayer] = useState(false)
  const [newLayerDraft, setNewLayerDraft] = useState<Record<string, any>>({})

  async function load() {
    if (!boreholeId) return
    setLoading(true)
    try {
      setBh(await api.getBorehole(boreholeId))
    } catch (e: any) {
      setError(e.message || 'Could not load this borehole.')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [boreholeId])

  function startEditMeta() {
    if (!bh) return
    setMetaDraft(Object.fromEntries(META_FIELDS.map((f) => [f.key, bh[f.key] ?? ''])))
    setEditingMeta(true)
  }

  async function saveMeta() {
    if (!boreholeId) return
    setError(null)
    try {
      const payload: Record<string, any> = {}
      for (const f of META_FIELDS) payload[f.key] = coerce(f.key, String(metaDraft[f.key] ?? ''))
      const updated = await api.updateBorehole(boreholeId, payload)
      setBh(updated)
      setEditingMeta(false)
    } catch (e: any) {
      setError(e.message || 'Could not save changes.')
    }
  }

  function startEditLayer(l: SoilLayer) {
    setLayerDraft(Object.fromEntries(LAYER_FIELDS.map((f) => [f.key, l[f.key] ?? ''])))
    setEditingLayerId(l.id)
  }

  async function saveLayer() {
    if (!boreholeId || !editingLayerId) return
    setError(null)
    try {
      const payload: Record<string, any> = {}
      for (const f of LAYER_FIELDS) payload[f.key] = coerce(f.key, String(layerDraft[f.key] ?? ''))
      const updated = await api.updateSoilLayer(boreholeId, editingLayerId, payload)
      setBh(updated)
      setEditingLayerId(null)
    } catch (e: any) {
      setError(e.message || 'Could not save this layer -- check the values (e.g. RQD/Core Recovery must be 0-100).')
    }
  }

  async function removeLayer(layerId: string) {
    if (!boreholeId) return
    if (!confirm('Delete this layer? This cannot be undone.')) return
    try {
      setBh(await api.deleteSoilLayer(boreholeId, layerId))
    } catch (e: any) {
      setError(e.message || 'Could not delete this layer.')
    }
  }

  async function saveNewLayer() {
    if (!boreholeId) return
    setError(null)
    try {
      const payload: Record<string, any> = {}
      for (const f of LAYER_FIELDS) {
        const v = coerce(f.key, String(newLayerDraft[f.key] ?? ''))
        if (v !== null) payload[f.key] = v
      }
      if (payload.from_m == null || payload.to_m == null) {
        setError('From (m) and To (m) are required for a new layer.')
        return
      }
      const updated = await api.addSoilLayer(boreholeId, payload)
      setBh(updated)
      setAddingLayer(false)
      setNewLayerDraft({})
    } catch (e: any) {
      setError(e.message || 'Could not add this layer -- check the values.')
    }
  }

  if (loading) return <div className="p-6 md:p-8 text-sm text-slate-500">Loading borehole...</div>
  if (!bh) return <div className="p-6 md:p-8 text-sm text-rose-400">{error || 'Borehole not found.'}</div>

  return (
    <div className="p-6 md:p-8 max-w-6xl">
      {projectId && (
        <Link to={`/projects/${projectId}`} className="text-sm text-slate-400 hover:text-slate-200 flex items-center gap-1.5 mb-4">
          <ArrowLeft size={14} /> Back to Project
        </Link>
      )}

      {error && (
        <div className="glass p-3 mb-4 text-sm text-rose-400 flex items-center gap-2">
          <AlertTriangle size={14} className="shrink-0" /> {error}
        </div>
      )}

      <div className="glass p-6 mb-6">
        <div className="flex items-start justify-between mb-3">
          <h1 className="font-display text-xl font-semibold text-slate-50">{bh.borehole_id}</h1>
          {!editingMeta ? (
            <button className="gm-btn-icon" onClick={startEditMeta}><Pencil size={15} /></button>
          ) : (
            <div className="flex gap-1.5">
              <button className="gm-btn-icon text-emerald-400" onClick={saveMeta}><Check size={15} /></button>
              <button className="gm-btn-icon" onClick={() => setEditingMeta(false)}><X size={15} /></button>
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {META_FIELDS.map((f) => (
            <div key={String(f.key)}>
              <label className="text-xs text-slate-500 block mb-1">{f.label}</label>
              {editingMeta ? (
                <input
                  className="gm-input w-full text-sm"
                  value={metaDraft[f.key] ?? ''}
                  onChange={(e) => setMetaDraft({ ...metaDraft, [f.key]: e.target.value })}
                />
              ) : (
                <div className="text-sm text-slate-200">{(bh[f.key] as any) ?? '—'}</div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="flex items-center justify-between mb-3">
        <h2 className="font-display text-base text-slate-100">Soil / Rock Layers ({bh.layers.length})</h2>
        <button className="gm-btn-secondary flex items-center gap-1.5 text-sm" onClick={() => { setAddingLayer(true); setNewLayerDraft({}) }}>
          <Plus size={14} /> Add layer
        </button>
      </div>

      <div className="glass overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-500 border-b border-white/10">
              {LAYER_FIELDS.map((f) => <th key={f.key} className="text-left py-2 px-2 whitespace-nowrap">{f.label}</th>)}
              <th className="text-left py-2 px-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {addingLayer && (
              <tr className="border-b border-white/5 bg-white/[0.03]">
                {LAYER_FIELDS.map((f) => (
                  <td key={f.key} className="py-1.5 px-2">
                    <input
                      className="gm-input w-24 text-xs"
                      value={newLayerDraft[f.key] ?? ''}
                      onChange={(e) => setNewLayerDraft({ ...newLayerDraft, [f.key]: e.target.value })}
                    />
                  </td>
                ))}
                <td className="py-1.5 px-2">
                  <div className="flex gap-1">
                    <button className="gm-btn-icon text-emerald-400" onClick={saveNewLayer}><Check size={14} /></button>
                    <button className="gm-btn-icon" onClick={() => setAddingLayer(false)}><X size={14} /></button>
                  </div>
                </td>
              </tr>
            )}
            {bh.layers.map((l) => (
              <tr key={l.id} className="border-b border-white/5">
                {LAYER_FIELDS.map((f) => (
                  <td key={f.key} className="py-1.5 px-2 text-slate-300 whitespace-nowrap">
                    {editingLayerId === l.id ? (
                      <input
                        className="gm-input w-24 text-xs"
                        value={layerDraft[f.key] ?? ''}
                        onChange={(e) => setLayerDraft({ ...layerDraft, [f.key]: e.target.value })}
                      />
                    ) : (
                      l[f.key] ?? '—'
                    )}
                  </td>
                ))}
                <td className="py-1.5 px-2">
                  {editingLayerId === l.id ? (
                    <div className="flex gap-1">
                      <button className="gm-btn-icon text-emerald-400" onClick={saveLayer}><Check size={14} /></button>
                      <button className="gm-btn-icon" onClick={() => setEditingLayerId(null)}><X size={14} /></button>
                    </div>
                  ) : (
                    <div className="flex gap-1">
                      <button className="gm-btn-icon" onClick={() => startEditLayer(l)}><Pencil size={13} /></button>
                      <button className="gm-btn-icon hover:!text-rose-400" onClick={() => removeLayer(l.id)}><Trash2 size={13} /></button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
            {bh.layers.length === 0 && !addingLayer && (
              <tr><td colSpan={LAYER_FIELDS.length + 1} className="py-6 text-center text-slate-500">No layers yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
