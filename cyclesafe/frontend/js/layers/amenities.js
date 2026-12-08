import { api } from '../api.js';
import { AMENITY_MIN_ZOOM } from '../config.js';
import { autoRefresh, bboxOf } from '../map.js';
import { AMENITY_STYLES } from '../theme.js';
import { escapeHtml, formatDistance } from '../ui.js';

export function amenityIcon(kind) {
  const style = AMENITY_STYLES[kind] ?? AMENITY_STYLES.bicycle_parking;
  return L.divIcon({
    className: '',
    iconSize: [26, 26],
    html: `<div class="amenity-icon" style="width:26px;height:26px"><i class="bi ${style.icon}"></i></div>`,
  });
}

export function amenityPopup(feature) {
  const { name, kind_label: kindLabel, tags = {}, distance_m: distance } = feature.properties;
  const [lng, lat] = feature.geometry.coordinates;
  const details = [
    tags.capacity && `${escapeHtml(tags.capacity)} spaces`,
    tags.covered === 'yes' && 'covered',
    tags.opening_hours && `Open: ${escapeHtml(tags.opening_hours)}`,
    distance != null && `${formatDistance(distance)} away`,
  ].filter(Boolean);
  const directions = `https://www.openstreetmap.org/directions?engine=fossgis_osrm_bike&route=%3B${lat}%2C${lng}`;
  return `
    <strong>${escapeHtml(name || kindLabel)}</strong><br>
    <span class="text-muted small">${escapeHtml(kindLabel)}</span>
    ${details.length ? `<div class="small">${details.join(' &middot; ')}</div>` : ''}
    <a class="btn btn-sm btn-outline-primary mt-2" href="${directions}" target="_blank" rel="noopener">Directions</a>`;
}

export function createAmenityLayer(map) {
  let enabledKinds = null;
  const cluster = L.markerClusterGroup({ disableClusteringAtZoom: 18, showCoverageOnHover: false }).addTo(map);

  const refresh = autoRefresh(map, async (isStale) => {
    if (!map.hasLayer(cluster) || map.getZoom() < AMENITY_MIN_ZOOM || enabledKinds?.length === 0) {
      cluster.clearLayers();
      return;
    }
    const geojson = await api.amenities(bboxOf(map), enabledKinds);
    if (isStale()) return;
    cluster.clearLayers();
    cluster.addLayer(L.geoJSON(geojson, {
      pointToLayer: (feature, latlng) => L.marker(latlng, { icon: amenityIcon(feature.properties.kind) }),
      onEachFeature: (feature, marker) => marker.bindPopup(amenityPopup(feature)),
    }));
  });

  /** @param {string[] | null} kinds  null shows every kind */
  function setKinds(kinds) {
    enabledKinds = kinds;
    refresh();
  }

  return { layer: cluster, refresh, setKinds };
}
