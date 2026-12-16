import { useState } from 'react'

// FICTIONAL geology. Zones are fractions of the alignment, so any project length works.
type Layer = [name: string, thickness: number, vp: number, vs: number, ohm: number]
type Zone = { to: number; name: string; desk: string; water: number; risks: string; layers: Layer[] }

export const ZONES: Zone[] = [
  { to: 0.18, name: 'A. Old lake deposits', desk: 'Flat low ground, former water body on old maps.', water: 1.5, risks: 'Consolidation and differential settlement; organic ground.',
    layers: [['Artificial fill', 2, 350, 160, 60], ['Peat and organic clay', 4, 900, 90, 15], ['Soft clay', 8, 1500, 130, 8], ['Stiff clay', 10, 1750, 280, 20], ['Weathered rock', 10, 2600, 550, 120]] },
  { to: 0.33, name: 'B. Residual and expansive soil', desk: 'Black surface soil, cracks in dry season, basalt mapped.', water: 6, risks: 'Swelling and shrinkage; variable rockhead.',
    layers: [['Expansive clay', 3, 450, 180, 10], ['Residual clayey silt', 5, 800, 260, 35], ['Highly weathered basalt', 7, 1800, 450, 90], ['Moderately weathered basalt', 8, 2800, 800, 300], ['Fresh basalt', 10, 4500, 1600, 1500]] },
  { to: 0.45, name: 'C. River channel', desk: 'Active river, sand bars, earlier channels likely.', water: 0.5, risks: 'Liquefaction, scour, artesian or river-connected water.',
    layers: [['Loose sand', 5, 1500, 140, 80], ['Silty sand', 6, 1600, 210, 55], ['Gravel and cobbles', 7, 2000, 420, 200], ['Slightly weathered rock', 10, 3600, 1100, 700]] },
  { to: 0.62, name: 'D. Alluvial plain', desk: 'Interbedded river deposits, dense urban cover.', water: 3, risks: 'Excavation stability, hydraulic uplift, adjacent buildings.',
    layers: [['Fill', 3, 380, 170, 50], ['Medium clay', 6, 1500, 200, 18], ['Medium dense sand', 9, 1700, 290, 90], ['Hard clay', 8, 1950, 420, 30], ['Weak rock', 10, 2700, 700, 180]] },
  { to: 0.82, name: 'E. Soil to rock transition with fault', desk: 'Lineament on imagery, rock exposed nearby.', water: 5, risks: 'Mixed tunnel face, water inflow, fault and crushed zone.',
    layers: [['Dense sand', 8, 800, 320, 250], ['Completely weathered rock', 7, 1700, 420, 70], ['Fault and shear zone (crushed rock)', 8, 2100, 550, 40], ['Jointed rock mass', 10, 3400, 1100, 600]] },
  { to: 1, name: 'F. Hill with rock and cavities', desk: 'Outcrops, sinkholes reported in limestone.', water: 12, risks: 'Cavities, wedge or planar failure, fractured rock water.',
    layers: [['Topsoil', 1, 300, 150, 100], ['Cemented gravelly soil', 4, 900, 380, 220], ['Fractured limestone', 10, 2600, 850, 400], ['Limestone with possible cavities', 8, 3200, 1100, 2500], ['Competent rock', 12, 4800, 1900, 4000]] },
]

type Method = { id: string; does: string; field: string; limit: string; plot?: 'vp' | 'vs' | 'ohm' }
const METHODS: Method[] = [
  { id: 'Seismic refraction', plot: 'vp', does: 'P-wave velocity and depth to harder layers.', field: 'Hammer or source, line of geophones; record first arrivals from both ends.', limit: 'Misses a slow layer under a fast one; saturated soil hides rockhead contrast.' },
  { id: 'MASW', plot: 'vs', does: 'Shear wave velocity (Vs) with depth from surface waves.', field: 'Geophone array and source; pick dispersion curve and invert.', limit: 'Smoothed, non-unique inversion; poorer resolution at depth.' },
  { id: 'Electrical resistivity tomography', plot: 'ohm', does: '2D resistivity section: water, clay, weak zones, cavities.', field: 'Electrodes along a line; switched current and voltage readings; inversion.', limit: 'Different materials give similar values; buried services and metal disturb it.' },
  { id: 'Electrical resistivity (sounding)', plot: 'ohm', does: 'Resistivity change with depth at one point.', field: 'Four electrodes with widening spacing.', limit: 'Assumes nearly horizontal layers.' },
  { id: 'Downhole seismic', plot: 'vs', does: 'Vs and Vp beside one borehole.', field: 'Surface source, geophone lowered down the hole.', limit: 'Needs a borehole; signal weakens with depth.' },
  { id: 'Crosshole seismic', plot: 'vs', does: 'Vs and Vp between boreholes at chosen depths.', field: 'Source in one hole, receivers in others; survey hole verticality.', limit: 'Costly; refraction through nearby fast layers can mislead.' },
  { id: 'Microtremor (Vs profiling)', plot: 'vs', does: 'Deeper Vs and site frequency from ambient noise.', field: 'Sensor array records background vibration.', limit: 'Coarse near surface; needs suitable noise.' },
  { id: 'GPR', does: 'Shallow utilities, voids and interfaces.', field: 'Antenna pulled along marked lines.', limit: 'Very shallow in wet clay or saline ground.' },
]
const UNIT = { vp: 'Vp (m/s)', vs: 'Vs (m/s)', ohm: 'Resistivity (ohm·m)' }
const COLORS = ['#9c7a54', '#6f7f6a', '#d9b86c', '#8d7b74', '#555b66']

function Result({ zone, method, seed }: { zone: Zone; method: Method; seed: number }) {
  if (!method.plot) return <p className="text-sm text-slate-300">A radargram simulation is not built yet for GPR.</p>
  const col = { vp: 2, vs: 3, ohm: 4 }[method.plot] as 2 | 3 | 4
  const vals = zone.layers.map((l, i) => Math.round(l[col] * (1 + 0.08 * Math.sin(seed * 9 + i * 4))))

  if (method.id === 'Seismic refraction') {
    // First arrival: earliest of the direct wave and head waves from faster layers
    const xs = Array.from({ length: 25 }, (_, i) => i * 5)
    const t = xs.map((x) => Math.min(x / vals[0], ...vals.slice(1).map((v, k) => {
      const upper = vals.slice(0, k + 1)
      if (upper.some((u) => u >= v)) return Infinity
      return x / v + upper.reduce((s, u, i) => s + (2 * zone.layers[i][1] * Math.cos(Math.asin(u / v))) / u, 0)
    })) * 1000)
    const max = Math.max(...t)
    return (
      <figure className="text-slate-400">
        <svg viewBox="0 0 300 170" className="w-full max-w-md">
          <path d="M30 5V140H290" stroke="currentColor" fill="none" />
          {xs.map((x, i) => <circle key={x} cx={30 + x * 2.1} cy={140 - (t[i] / max) * 130} r="3" fill="#f97316" />)}
          <text x="30" y="160" fontSize="10" fill="currentColor">Offset 0 to 120 m. Time 0 to {max.toFixed(0)} ms</text>
        </svg>
        <figcaption className="text-xs">Raw first arrivals. Each change of slope suggests a faster layer; velocity = distance / time along that segment.</figcaption>
      </figure>
    )
  }
  const top = Math.max(...vals)
  let depth = 0
  return (
    <table className="w-full text-sm text-slate-300">
      <thead><tr className="text-left"><th>Depth (m)</th><th>{UNIT[method.plot]}</th></tr></thead>
      <tbody>{vals.map((v, i) => {
        const from = depth
        depth += zone.layers[i][1]
        return <tr key={i}><td>{from} to {depth}</td><td><div className="h-2 rounded bg-violet-500" style={{ width: `${(v / top) * 100}%` }} />{v}</td></tr>
      })}</tbody>
    </table>
  )
}

export default function Geology({ length }: { length: number }) {
  const [at, setAt] = useState(0.1)
  const [id, setId] = useState('MASW')
  const [ran, setRan] = useState(false)
  const [shown, setShown] = useState(false)
  const n = ZONES.findIndex((z) => at <= z.to)
  const zone = ZONES[n]
  const method = METHODS.find((m) => m.id === id)!
  const reset = () => { setRan(false); setShown(false) }

  return (
    <section className="glass rounded-2xl p-4 space-y-3">
      <h2 className="font-semibold text-slate-50">Geology and geophysics</h2>
      <p className="text-xs text-slate-400">Fictional geology, simulated survey data. Not yet linked to the layers drawn in the 3D model. Not reviewed by a qualified engineer.</p>

      <label className="block text-sm text-slate-100">Survey location: {((at * length) / 1000).toFixed(2)} km
        <input type="range" min={0.01} max={1} step={0.01} value={at} className="w-full" onChange={(e) => { setAt(Number(e.target.value)); reset() }} />
      </label>
      <div className="text-sm text-slate-300">
        <p className="text-slate-100 font-semibold">{zone.name}</p>
        <p>Desk study: {zone.desk}</p>
        <p>To check: {zone.risks}</p>
      </div>

      <select aria-label="Geophysical method" className="gm-input w-full text-sm" value={id} onChange={(e) => { setId(e.target.value); reset() }}>
        {METHODS.map((m) => <option key={m.id}>{m.id}</option>)}
      </select>
      <ul className="text-sm text-slate-300 space-y-1">
        <li>Gives: {method.does}</li><li>Field work: {method.field}</li><li>Limitation: {method.limit}</li>
      </ul>
      <button className="rounded-lg bg-violet-600 text-white px-4 py-2 text-sm" onClick={() => setRan(true)}>Run survey</button>
      {ran && <Result zone={zone} method={method} seed={at} />}
      {ran && <button className="block underline text-sm text-slate-100" onClick={() => setShown(!shown)}>{shown ? 'Hide' : 'Compare with'} ground truth</button>}
      {ran && shown && (
        <div className="text-sm text-slate-300">
          {zone.layers.map(([name, h], i) => <div key={name} className="rounded px-2 py-1 text-white" style={{ background: COLORS[i] }}>{name}, {h} m</div>)}
          <p className="mt-1">Groundwater about {zone.water} m below ground. In a real project only boreholes can confirm this.</p>
        </div>
      )}

      <details>
        <summary className="cursor-pointer text-sm text-slate-100">Interpreted geological section (training answer key)</summary>
        <div className="overflow-x-auto mt-2">
          <div className="flex min-w-[720px] items-start">
            {ZONES.map((z, i) => (
              <div key={z.name} style={{ width: `${(z.to - (ZONES[i - 1]?.to ?? 0)) * 100}%` }}>
                <div className="text-xs text-slate-100 h-8">{z.name}</div>
                {z.layers.map((l, k) => <div key={l[0]} title={l[0]} className="text-[10px] leading-tight text-white overflow-hidden px-0.5" style={{ background: COLORS[k], height: l[1] * 6 }}>{l[0]}</div>)}
              </div>
            ))}
          </div>
        </div>
        <p className="text-xs text-slate-400 mt-1">Zone boundaries are interpreted, not measured. Real contacts are rarely vertical or sharp.</p>
      </details>
    </section>
  )
}
