// RG-METRO-001. FICTIONAL training layout. Length comes from the data, never from the UI.
export type Segment = { from: number; to: number; name: string; kind: 'surface' | 'elevated' | 'river' | 'underground'; asks: string[] }

const seg = (from: number, to: number, name: string, kind: Segment['kind'], ...asks: string[]): Segment => ({ from, to, name, kind, asks })

export const project = {
  id: 'RG-METRO-001',
  name: 'Fictional 10 km Metro Engineering Project',
  segments: [
    seg(0, 900, 'Depot and embankment', 'surface', 'How much will the ground settle under the fill, and how fast?', 'Is the embankment stable during and after filling?'),
    seg(900, 2000, 'MSE ramp and gentle climb', 'surface', 'Can the foundation soil carry the reinforced fill?', 'What differential settlement can the ramp tolerate?'),
    seg(2000, 2350, 'Elevated viaduct', 'elevated', 'What foundation suits each pier?', 'How variable is the founding stratum between piers?'),
    seg(2350, 2650, 'Elevated station', 'elevated', 'What loads and settlement limits govern the foundations?'),
    seg(2650, 3300, 'Viaduct, variable foundation zone', 'elevated', 'Where does the founding condition change?'),
    seg(3300, 3900, 'River crossing', 'river', 'How deep could scour reach?', 'How is groundwater connected to the river?'),
    seg(3900, 5000, 'Viaduct and ramp transition', 'elevated', 'How will settlement differ across the structure change?'),
    seg(5000, 5800, 'Cut-and-cover transition', 'underground', 'What support and dewatering will the excavation need?', 'Is basal heave or hydraulic uplift a risk?'),
    seg(5800, 6200, 'Underground station', 'underground', 'How will deep excavation affect adjacent buildings?', 'What groundwater pressures act on walls and base slab?'),
    seg(6200, 7600, 'Bored tunnel', 'underground', 'What face support pressure is needed?', 'What surface settlement is acceptable?'),
    seg(7600, 8700, 'Mixed-ground tunnel', 'underground', 'Where does soil give way to rock at the face?', 'How will the machine and face support cope?'),
    seg(8700, 10000, 'Tunnel and geological transition', 'underground', 'Are there weak or fractured zones to locate?', 'What does groundwater in rock do to the works?'),
  ],
}

export const stages: [string, string][] = [
  ['Create', 'Structure builder'], ['Explore', 'Alignment view'], ['Investigate', 'Boreholes and geophysics'],
  ['Test', 'Field and laboratory'], ['Interpret', 'Parameters'], ['Model', 'Ground model'],
  ['Analyse', 'Calculations'], ['Design', 'Foundations and tunnel'], ['Monitor', 'Instrumentation'], ['Report', 'Factual and interpretative'],
]
