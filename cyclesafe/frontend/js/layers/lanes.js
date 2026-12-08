/**
 * Cycle lane layer: coloured lines by lane type, loaded for the visible area.
 */
/* global L */
import { api } from '../api.js';
import { LANE_MIN_ZOOM } from '../config.js';
import { autoRefresh, bboxOf } from '../map.js';
import { LANE_STYLES } from '../theme.js';
import { escapeHtml } from '../ui.js';

export function createLaneLayer(map) {
  const zoomHint = document.getElementById('zoom-hint');

  const layer = L.geoJSON(null, {
    style: (feature) => LANE_STYLES[feature.properties.lane_type] ?? LANE_STYLES.lane,
    onEachFeature: (feature, line) => {
      const { name, lane_type_label: typeLabel, surface } = feature.properties;
      line.bindPopup(`
        <strong>${escapeHtml(name || 'Unnamed cycle route')}</strong><br>
        ${escapeHtml(typeLabel)}${surface ? ` &middot; ${escapeHtml(surface)}` : ''}`);
    },
  }).addTo(map);

  const refresh = autoRefresh(map, async (isStale) => {
    const visible = map.hasLayer(layer);
    const zoomedOut = map.getZoom() < LANE_MIN_ZOOM;
    zoomHint.classList.toggle('d-none', !(visible && zoomedOut));
    if (!visible || zoomedOut) {
      layer.clearLayers();
      return;
    }
    const geojson = await api.lanes(bboxOf(map));
    if (isStale()) return;
    layer.clearLayers();
    layer.addData(geojson);
    layer.bringToBack(); // keep lines under the markers
  });

  return { layer, refresh };
}

/** Build the colour key shown in the Layers panel. */
export function renderLaneLegend(container, laneTypes) {
  container.innerHTML = laneTypes.map(({ value, label }) => {
    const style = LANE_STYLES[value] ?? LANE_STYLES.lane;
    const borderStyle = style.dashArray ? 'dashed' : 'solid';
    return `<div><span class="legend-swatch" style="border-top: 4px ${borderStyle} ${style.color}"></span>${escapeHtml(label)}</div>`;
  }).join('');
}
