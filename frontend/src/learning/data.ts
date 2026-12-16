const names = ['Engineering Fundamentals', 'Engineering Geology', 'Site Investigation', 'Field Testing',
  'Soil Laboratory', 'Rock Laboratory', 'Geophysics', 'Shallow Foundations', 'Deep Foundations',
  'Retaining Structures', 'Ground Improvement', 'Slopes and Embankments', 'Excavation and Underground Structures',
  'Rock Engineering', 'Tunnels and Numerical Modelling', 'Special Geotechnics and Capstone']

export const lessons = [{ id: 'effective-stress', worldId: '1', title: 'Effective stress' }]
export const worlds = names.map((name, i) => ({ id: String(i + 1), name }))
