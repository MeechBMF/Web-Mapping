/**
 * Leaflet map setup plus shared map behaviour:
 *  - the OpenStreetMap base layer
 *  - the "you are here" marker
 *  - interaction modes (what a tap on the map means right now)
 *  - autoRefresh(): reload a data layer whenever the map moves
 */
/* global L */
import { START_VIEW } from './config.js';
import { debounce, hideHint, showHint, toast } from './ui.js';

export function createMap() {
  // preferCanvas: draw lanes on one <canvas> instead of hundreds of SVG
  // elements - much lighter on phones.
  const map = L.map('map', { zoomControl: false, preferCanvas: true }).setView(START_VIEW.center, START_VIEW.zoom);
  L.control.zoom({ position: 'topleft' }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    // crossOrigin lets the service worker cache tiles as normal (non-opaque)
    // responses, which use far less browser storage quota.
    crossOrigin: true,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  return map;
}

/** Map bounds as "west,south,east,north" - the format our API expects. */
export const bboxOf = (map) => map.getBounds().toBBoxString();

// ---------------------------------------------------------------------------
// "You are here" marker
// ---------------------------------------------------------------------------
export function createUserMarker(map) {
  const icon = L.divIcon({ className: '', html: '<div class="user-dot"></div>', iconSize: [18, 18] });
  let marker = null;
  let accuracyCircle = null;
  return {
    update(latlng, accuracy = 0) {
      if (!marker) {
        marker = L.marker(latlng, { icon, interactive: false, zIndexOffset: 1000 }).addTo(map);
        accuracyCircle = L.circle(latlng, { radius: accuracy, weight: 1, fillOpacity: 0.08, interactive: false }).addTo(map);
      }
      marker.setLatLng(latlng);
      accuracyCircle.setLatLng(latlng).setRadius(accuracy);
    },
    get latlng() {
      return marker?.getLatLng() ?? null;
    },
  };
}

// ---------------------------------------------------------------------------
// Interaction modes
// ---------------------------------------------------------------------------
// Normally a map tap does nothing special. While reporting a hazard, a tap
// places the hazard; while drawing a route, a tap adds a point. Only one
// mode can be active at once, which avoids a tangle of if-statements.
let activeMode = null;

export function enterMode(map, { name, hint, buttonLabel = 'Cancel', onMapClick, onExit }) {
  exitMode(map);
  activeMode = { name, onMapClick, onExit };
  map.getContainer().style.cursor = 'crosshair';
  showHint(hint, { buttonLabel, onButton: () => exitMode(map) });
}

export function exitMode(map) {
  if (!activeMode) return;
  const { onExit } = activeMode;
  activeMode = null;
  map.getContainer().style.cursor = '';
  hideHint();
  onExit?.();
}

export const currentMode = () => activeMode?.name ?? null;

export function handleMapClick(event) {
  activeMode?.onMapClick?.(event);
}

// ---------------------------------------------------------------------------
// Auto-refreshing layers
// ---------------------------------------------------------------------------
/**
 * Call `load(isStale)` whenever the map stops moving.
 *
 * Two subtle problems are handled here once, for every layer:
 * 1. Out-of-order responses: if you pan twice quickly, the first request may
 *    finish last. `isStale()` tells `load` to throw away old results.
 * 2. Opening a popup pans the map, which would reload the layer, which would
 *    delete the marker and close the popup. So we wait until it's closed.
 */
export function autoRefresh(map, load, { delay = 300 } = {}) {
  let latestRequest = 0;
  let popupOpen = false;
  let refreshPending = false;

  async function refresh() {
    if (popupOpen) {
      refreshPending = true;
      return;
    }
    const requestId = ++latestRequest;
    try {
      await load(() => requestId !== latestRequest);
    } catch (err) {
      console.error(err);
      if (!err.isNetworkError) toast(err.message, 'danger');
    }
  }

  map.on('popupopen', () => { popupOpen = true; });
  map.on('popupclose', () => {
    popupOpen = false;
    if (refreshPending) {
      refreshPending = false;
      refresh();
    }
  });
  map.on('moveend', debounce(refresh, delay));
  return refresh;
}
