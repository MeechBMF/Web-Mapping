/**
 * "Near me": list the closest amenities of one kind, nearest first.
 * The sorting by real distance happens in PostGIS (see AmenityViewSet.nearby).
 */
/* global L */
import { api } from '../api.js';
import { AMENITY_STYLES } from '../theme.js';
import { escapeHtml, formatDistance, getPosition, panels, toast } from '../ui.js';
import { amenityIcon, amenityPopup } from '../layers/amenities.js';

export function initNearby({ map, meta, userMarker }) {
  const kindsEl = document.getElementById('nearby-kinds');
  const resultsEl = document.getElementById('nearby-results');
  const highlight = L.layerGroup().addTo(map);
  let selectedKind = 'bicycle_repair_station';

  kindsEl.innerHTML = meta.amenity_kinds.map(({ value, label }) => `
    <button class="btn btn-sm ${value === selectedKind ? 'btn-success' : 'btn-outline-success'}" data-kind="${value}">
      <i class="bi ${(AMENITY_STYLES[value] ?? {}).icon}"></i> ${escapeHtml(label)}
    </button>`).join('');

  kindsEl.addEventListener('click', (event) => {
    const button = event.target.closest('[data-kind]');
    if (!button) return;
    selectedKind = button.dataset.kind;
    kindsEl.querySelectorAll('[data-kind]').forEach((b) => {
      b.classList.toggle('btn-success', b === button);
      b.classList.toggle('btn-outline-success', b !== button);
    });
    search();
  });

  async function search() {
    resultsEl.innerHTML = '<div class="text-muted small p-2">Finding your location...</div>';
    try {
      const position = await getPosition();
      userMarker.update([position.lat, position.lng], position.accuracy);
      const geojson = await api.nearbyAmenities(position.lat, position.lng, { kind: selectedKind, radius: 5000, limit: 15 });
      render(geojson.features);
    } catch (err) {
      resultsEl.innerHTML = `<div class="text-danger small p-2">${escapeHtml(err.message)}</div>`;
    }
  }

  function render(features) {
    if (!features.length) {
      resultsEl.innerHTML = '<div class="text-muted small p-2">Nothing found within 5 km.</div>';
      return;
    }
    resultsEl.innerHTML = '';
    for (const feature of features) {
      const { name, kind_label: kindLabel, distance_m: distance } = feature.properties;
      const item = document.createElement('button');
      item.className = 'list-group-item list-group-item-action d-flex justify-content-between align-items-center';
      item.innerHTML = `<span>${escapeHtml(name || kindLabel)}</span>
        <span class="badge text-bg-light">${formatDistance(distance)}</span>`;
      item.addEventListener('click', () => show(feature));
      resultsEl.append(item);
    }
  }

  function show(feature) {
    const [lng, lat] = feature.geometry.coordinates;
    highlight.clearLayers();
    const marker = L.marker([lat, lng], { icon: amenityIcon(feature.properties.kind), zIndexOffset: 1500 })
      .bindPopup(amenityPopup(feature))
      .addTo(highlight);
    panels.close('panel-nearby');
    map.flyTo([lat, lng], 17);
    map.once('moveend', () => marker.openPopup());
  }

  document.getElementById('panel-nearby').addEventListener('shown.bs.offcanvas', () => {
    search().catch((err) => toast(err.message, 'danger'));
  });
}
