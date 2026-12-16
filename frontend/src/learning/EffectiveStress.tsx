import { useState, ReactNode } from 'react'
import { Link } from 'react-router-dom'

const GW = 9.81, BULK = 18, SAT = 20, Z = 5

function Layer({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="glass rounded-2xl p-4">
      <summary className="cursor-pointer font-semibold text-slate-100">{title}</summary>
      <div className="mt-3 space-y-3 text-sm leading-relaxed text-slate-300">{children}</div>
    </details>
  )
}

function Question({ q, options, answer, why }: { q: string; options: string[]; answer: number; why: string }) {
  const [picked, setPicked] = useState<number | null>(null)
  return (
    <div className="space-y-2">
      <p className="text-slate-100">{q}</p>
      {options.map((o, i) => (
        <button key={o} onClick={() => setPicked(i)}
          className={`block w-full text-left rounded-lg border px-3 py-2 ${picked === i ? 'border-violet-500' : 'border-slate-500/30'}`}>{o}</button>
      ))}
      {picked !== null && <p>{picked === answer ? 'Correct. ' : 'Not correct. '}{why}</p>}
    </div>
  )
}

export default function EffectiveStress() {
  const [wt, setWt] = useState(2)
  const total = BULK * wt + SAT * (Z - wt)
  const u = GW * (Z - wt)
  const eff = total - u
  const x = (s: number) => 30 + s * 2.4
  const y = (z: number) => 10 + z * 30
  const line = (a: number, b: number) => `${x(0)},${y(0)} ${x(a)},${y(wt)} ${x(b)},${y(Z)}`

  return (
    <div className="space-y-3">
      <div className="glass rounded-2xl p-4">
        <label className="block text-sm text-slate-300">
          Water table depth: <b>{wt.toFixed(1)} m</b>
          <input type="range" min={0} max={Z} step={0.5} value={wt} onChange={(e) => setWt(Number(e.target.value))} className="w-full" />
        </label>
        <svg viewBox="0 0 280 175" className="w-full max-w-md text-slate-400" role="img" aria-label="Stress against depth">
          <path d="M30 10V160M30 10H270" stroke="currentColor" fill="none" />
          <path d={`M30 ${y(wt)}H270`} stroke="#0ea5e9" strokeDasharray="4" />
          <polyline points={line(BULK * wt, total)} fill="none" stroke="currentColor" strokeWidth="2" />
          <polyline points={line(0, u)} fill="none" stroke="#0ea5e9" strokeWidth="2" />
          <polyline points={line(BULK * wt, eff)} fill="none" stroke="#f97316" strokeWidth="3" />
          <text x="32" y="172" fontSize="10" fill="currentColor">Grey: total. Blue: pore water. Orange: effective.</text>
        </svg>
        <p className="text-sm text-slate-100">At 5 m (kPa): total {total.toFixed(1)}, pore {u.toFixed(1)}, effective <b>{eff.toFixed(1)}</b></p>
        <p className="text-xs text-slate-400">Simplified fictional sand: 18 kN/m³ above water table, 20 kN/m³ below, hydrostatic water, no capillary rise or flow.</p>
      </div>

      <Layer title="1. Understand">
        <p>Soil is grains plus voids filled with water and air. The weight above a point is shared between the grain skeleton and the pore water. Effective stress is the part that controls how the soil compresses and how much shear it can resist.</p>
        <p>Example: heavy pumping lowers the water table, effective stress rises and the ground can settle. Know first: unit weight, water table, pore water pressure.</p>
      </Layer>
      <Layer title="2. Explore">
        <p>Terzaghi’s principle for saturated soil: σ′ = σ − u. Here σ = Σγh (kPa) and, for still water, u = γw × depth below water table (γw = 9.81 kN/m³).</p>
        <p>Below the water table with no flow, the gain in σ′ per metre is γsat − γw.</p>
        <p>Limits: partly saturated soil needs other treatment; seepage or recent loading makes u differ from hydrostatic. Rock joints and unusual materials need separate care.</p>
      </Layer>
      <Layer title="3. Visualize">
        <p>Move the slider. Raising the water table increases pore pressure faster than total stress, so effective stress falls.</p>
      </Layer>
      <Layer title="4. Investigate">
        <p>Record water levels in boreholes after they stabilise, and use piezometers where pressure may not be hydrostatic or changes with season. Obtain unit weight from undisturbed samples or field density tests, with water content.</p>
        <p>Check: a level read during drilling may not be the true groundwater level.</p>
      </Layer>
      <Layer title="5. Calculate">
        <p>Water table at 2 m, point at 5 m.</p>
        <p>σ = 18 × 2 + 20 × 3 = 96 kPa<br />u = 9.81 × 3 = 29.43 kPa<br />σ′ = 96 − 29.43 = 66.57 kPa</p>
        <p>Water table at ground level: σ = 100, u = 49.05, σ′ = 50.95 kPa, about 23% less.</p>
      </Layer>
      <Layer title="6. Apply">
        <p>For foundations on sand, check the highest credible water table, not only the level on the day of drilling. In excavations, upward seepage reduces σ′; it reaches zero at a critical gradient ic = (γsat − γw)/γw, here 1.04 (quick condition).</p>
        <p><Link className="underline" to="/calculators">Open the bearing capacity calculators</Link></p>
      </Layer>
      <Layer title="7. Master">
        <Question q="The water table rises. At a point below it, effective stress:" options={['Increases', 'Decreases', 'Stays the same']} answer={1} why="Pore pressure rises more than total stress." />
        <Question q="σ = 150 kPa and u = 60 kPa. σ′ is:" options={['210 kPa', '60 kPa', '90 kPa']} answer={2} why="150 − 60 = 90." />
        <Question q="A lake above a saturated bed gets 2 m deeper. After equilibrium, σ′ in the bed:" options={['Is unchanged', 'Increases', 'Decreases']} answer={0} why="σ and u both rise by the same amount." />
        <p>Mission: for your own borehole, compute σ′ at founding depth for the observed and highest water table.</p>
      </Layer>
      <p className="text-xs text-slate-400">Connected topics: seepage, consolidation, shear strength, settlement, liquefaction (lessons not built yet). Content not yet reviewed by a qualified engineer.</p>
    </div>
  )
}
