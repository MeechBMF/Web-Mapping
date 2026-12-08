/**
 * CycleSafe entry point: builds the map, creates each layer and feature,
 * and connects them to the buttons. Each module does one job; this file
 * just wires them together.
 */
import { api } from './api.js';
import { createMap, createUserMarker, exitMode, handleMapClick } from './map.js';
import { getPosition, panels, toast } from './ui.js';
import { AMENITY_STYLES } from './theme.js';
import { createLaneLayer, renderLaneLegend } from './layers/lanes.js';
import { createHazardLayer } from './layers/hazards.js';
import { createAmenityLayer } from './layers/amenities.js';
import { initReport } from './features/report.js';
import { initNearby } from './features/nearby.js';
import { initRoute } from './features/route.js';
import { initRide } from './features/ride.js';

async function main() {
  const map = createMap();
  map.on('click', handleMapClick);

  // Labels for categories/lane types come from the server (cached offline
  // by the service worker after the first visit).
  const meta = await api.meta();

  const userMarker = createUserMarker(map);
  const lanes = createLaneLayer(map);
  const hazards = createHazardLayer(map);
  const amenities = createAmenityLayer(map);

  setUpLayerPanel(map, meta, { lanes, hazards, amenities });
  setUpBottomNav(map);

  const report = initReport({ map, meta, hazards, userMarker });
  initNearby({ map, meta, userMarker });
  initRoute({ map });
  initRide({ map, userMarker });

  document.getElementById('btn-report').addEventListener('click', report.start);
  document.getElementById('btn-locate').addEventListener('click', async () => {
    try {
      const { lat, lng, accuracy } = await getPosition();
      userMarker.update([lat, lng], accuracy);
      map.flyTo([lat, lng], Math.max(map.getZoom(), 16));
    } catch (err) {
      toast(err.message, 'warning');
    }
  });

  [lanes, hazards, amenities].forEach((layer) => layer.refresh());
}

/** Layer on/off switches, the lane colour key and amenity filters. */
function setUpLayerPanel(map, meta, layers) {
  const toggles = { 'toggle-lanes': layers.lanes, 'toggle-hazards': layers.hazards, 'toggle-amenities': layers.amenities };
  for (const [id, { layer, refresh }] of Object.entries(toggles)) {
    document.getElementById(id).addEventListener('change', (event) => {
      if (event.target.checked) map.addLayer(layer);
      else map.removeLayer(layer);
      refresh();
    });
  }

  renderLaneLegend(document.getElementById('lane-legend'), meta.lane_types);

  const filters = document.getElementById('amenity-filters');
  filters.innerHTML = meta.amenity_kinds.map(({ value, label }) => `
    <input type="checkbox" class="btn-check" id="kind-${value}" value="${value}" checked>
    <label class="btn btn-sm btn-outline-success" for="kind-${value}">
      <i class="bi ${(AMENITY_STYLES[value] ?? {}).icon}"></i> ${label}
    </label>`).join('');
  filters.addEventListener('change', () => {
    const checked = [...filters.querySelectorAll('input:checked')].map((input) => input.value);
    // All ticked = no filter (null); otherwise only the ticked kinds.
    layers.amenities.setKinds(checked.length === meta.amenity_kinds.length ? null : checked);
  });
}

/** Bottom navigation: each button opens its panel and is highlighted while open. */
function setUpBottomNav(map) {
  document.querySelectorAll('.bottom-nav [data-panel]').forEach((button) => {
    const panel = document.getElementById(button.dataset.panel);
    button.addEventListener('click', () => {
      exitMode(map);
      panels.open(button.dataset.panel);
    });
    panel.addEventListener('show.bs.offcanvas', () => button.classList.add('active'));
    panel.addEventListener('hide.bs.offcanvas', () => button.classList.remove('active'));
  });
}

/** Online/offline badge in the top bar. */
function setUpNetworkStatus() {
  const badge = document.getElementById('net-status');
  const update = () => {
    badge.textContent = navigator.onLine ? 'Online' : 'Offline';
    badge.className = `badge rounded-pill ${navigator.onLine ? 'text-bg-success' : 'text-bg-warning'}`;
  };
  window.addEventListener('online', update);
  window.addEventListener('offline', update);
  update();
}

/** Register the service worker that makes this a Progressive Web App. */
async function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  try {
    await navigator.serviceWorker.register('sw.js');
  } catch (err) {
    console.warn('Service worker registration failed', err);
  }
}

setUpNetworkStatus();
registerServiceWorker();
main().catch((err) => {
  console.error(err);
  toast(`Could not start CycleSafe: ${err.message}`, 'danger', 10000);
});
