/**
 * Visual styling per data type: colours and Bootstrap Icons.
 * (Labels come from the API's /api/meta/ endpoint; only looks live here.)
 */
export const LANE_STYLES = {
  track: { color: '#15803d', weight: 5 },
  lane: { color: '#2563eb', weight: 4 },
  shared: { color: '#ea580c', weight: 4, dashArray: '8 6' },
  path: { color: '#7c3aed', weight: 4, dashArray: '2 7' },
};

export const HAZARD_STYLES = {
  pothole: { color: '#b45309', icon: 'bi-cone-striped' },
  glass: { color: '#7c3aed', icon: 'bi-exclamation-diamond-fill' },
  parked_car: { color: '#dc2626', icon: 'bi-car-front-fill' },
  obstruction: { color: '#ea580c', icon: 'bi-sign-stop-fill' },
  flooding: { color: '#0284c7', icon: 'bi-water' },
  roadworks: { color: '#ca8a04', icon: 'bi-hammer' },
  junction: { color: '#be123c', icon: 'bi-signpost-split-fill' },
  other: { color: '#475569', icon: 'bi-question-circle-fill' },
};

export const AMENITY_STYLES = {
  bicycle_parking: { icon: 'bi-p-square-fill' },
  bicycle_repair_station: { icon: 'bi-tools' },
  bicycle_shop: { icon: 'bi-shop' },
  bicycle_rental: { icon: 'bi-bicycle' },
  drinking_water: { icon: 'bi-droplet-fill' },
  compressed_air: { icon: 'bi-wind' },
};

export const GRADE_COLOURS = { A: '#15803d', B: '#65a30d', C: '#ca8a04', D: '#ea580c', E: '#dc2626' };

/** Look up a label for a value from a /api/meta/ choices list. */
export const labelFor = (choices, value) => choices?.find((c) => c.value === value)?.label ?? value;
