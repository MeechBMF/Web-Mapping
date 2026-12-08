/**
 * Route safety check: draw a route by tapping the map, then ask the server
 * (POST /api/routes/check/) how much of it is on cycle lanes, which hazards
 * are on it, and where you can get water or fix a puncture along the way.
 */
/* global L */
import { api } from '../api.js';
import { enterMode, exitMode, currentMode } from '../map.js';
import { GRADE_COLOURS } from '../theme.js';
import { escapeHtml, formatDistance, panels, toast } from '../ui.js';
import { amenityIcon, amenityPopup } from '../layers/amenities.js';
import { hazardIcon } from '../layers/hazards.js';

export function initRoute({ map }) {
  const points = [];
  const line = L.polyline([], { color: '#1e293b', weight: 5, dashArray: '10 6' }).addTo(map);
  const vertices = L.layerGroup().addTo(map);
  const results = L.layerGroup().addTo(map);

  const drawButton = document.getElementById('route-draw');
  const undoButton = document.getElementById('route-undo');
  const clearButton = document.getElementById('route-clear');
  const checkButton = document.getElementById('route-check');
  const resultEl = document.getElementById('route-result');

  function updateButtons() {
    checkButton.disabled = points.length < 2;
    undoButton.disabled = points.length === 0;
    clearButton.disabled = points.length === 0;
  }

  function redraw() {
    line.setLatLngs(points).setStyle({ color: '#1e293b', dashArray: '10 6' });
    vertices.clearLayers();
    points.forEach((latlng) => L.circleMarker(latlng, { radius: 5, color: '#fff', weight: 2, fillColor: '#1e293b', fillOpacity: 1 }).addTo(vertices));
    results.clearLayers();
    resultEl.innerHTML = '';
    updateButtons();
  }

  function startDrawing() {
    // Hide the panel so the whole map is free for tapping.
    panels.close('panel-route');
    enterMode(map, {
      name: 'route',
      hint: 'Tap the map to add points to your route',
      buttonLabel: 'Done',
      onMapClick: (event) => {
        points.push(event.latlng);
        redraw();
      },
      onExit: () => panels.open('panel-route'),
    });
  }

  async function check() {
    if (currentMode() === 'route') exitMode(map);
    checkButton.disabled = true;
    resultEl.innerHTML = '<div class="text-muted small">Analysing route...</div>';
    try {
      // GeoJSON order is [longitude, latitude] - the opposite of Leaflet!
      const report = await api.checkRoute(points.map(({ lat, lng }) => [lng, lat]));
      showReport(report);
    } catch (err) {
      resultEl.innerHTML = '';
      toast(err.message, 'danger');
    } finally {
      updateButtons();
    }
  }

  function showReport(report) {
    const colour = GRADE_COLOURS[report.grade];
    line.setStyle({ color: colour, dashArray: null });

    results.clearLayers();
    L.geoJSON(report.hazards, {
      pointToLayer: (f, latlng) => L.marker(latlng, { icon: hazardIcon(f.properties.category, f.properties.severity) }),
      onEachFeature: (f, marker) => marker.bindPopup(
        `<strong>${escapeHtml(f.properties.category_label)}</strong><br>${formatDistance(f.properties.distance_along_m)} into your route`),
    }).addTo(results);
    L.geoJSON(report.amenities, {
      pointToLayer: (f, latlng) => L.marker(latlng, { icon: amenityIcon(f.properties.kind) }),
      onEachFeature: (f, marker) => marker.bindPopup(amenityPopup(f)),
    }).addTo(results);

    const hazardItems = report.hazards.features.map(({ properties: p }) => `
      <li class="list-group-item d-flex justify-content-between">
        <span>${escapeHtml(p.category_label)} <span class="text-muted small">(${escapeHtml(p.severity_label)})</span></span>
        <span class="text-muted small">at ${formatDistance(p.distance_along_m)}</span>
      </li>`).join('');
    const amenityCounts = report.amenities.features.reduce((counts, { properties: p }) => {
      counts[p.kind_label] = (counts[p.kind_label] ?? 0) + 1;
      return counts;
    }, {});
    const amenitySummary = Object.entries(amenityCounts)
      .map(([label, count]) => `${count} &times; ${escapeHtml(label)}`).join(', ');

    resultEl.innerHTML = `
      <div class="d-flex gap-3 align-items-center mb-3">
        <div class="score-badge" style="background:${colour}">
          <span class="grade">${report.grade}</span><span class="score">${report.safety_score}/100</span>
        </div>
        <div class="flex-fill">
          <div class="fw-semibold">${formatDistance(report.length_m)} route</div>
          <div class="small text-muted mb-1">${report.lane_coverage_pct}% on cycle lanes or paths</div>
          <div class="progress" role="progressbar" aria-valuenow="${report.lane_coverage_pct}" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar bg-success" style="width:${report.lane_coverage_pct}%"></div>
          </div>
        </div>
      </div>
      <h6>${report.hazards.features.length ? 'Hazards on this route' : 'No reported hazards on this route'}</h6>
      ${hazardItems ? `<ul class="list-group list-group-flush mb-3">${hazardItems}</ul>` : ''}
      <h6>Along the way</h6>
      <p class="small text-muted">${amenitySummary || 'No repair stands, water or pumps within 150 m.'}</p>`;

    map.fitBounds(line.getBounds(), { padding: [30, 30] });
  }

  drawButton.addEventListener('click', startDrawing);
  undoButton.addEventListener('click', () => { points.pop(); redraw(); });
  clearButton.addEventListener('click', () => { points.length = 0; redraw(); });
  checkButton.addEventListener('click', check);
  updateButtons();
}
