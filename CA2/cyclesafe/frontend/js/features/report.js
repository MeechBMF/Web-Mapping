/**
 * "Report a hazard" flow:
 *   1. tap the red button  ->  2. tap the map (or use GPS)  ->
 *   3. fill in the form    ->  4. POST to /api/hazards/ (or queue offline)
 */
/* global L */
import { api } from '../api.js';
import { enterMode, exitMode } from '../map.js';
import { HAZARD_STYLES } from '../theme.js';
import { escapeHtml, getPosition, panels, toast } from '../ui.js';
import { enqueue, flush, pendingCount } from './offline-queue.js';
import { hazardIcon } from '../layers/hazards.js';

export function initReport({ map, meta, hazards, userMarker }) {
  const form = document.getElementById('report-form');
  const panelEl = document.getElementById('panel-report');
  const locationText = document.getElementById('report-location');
  let marker = null;
  let submitted = false;

  // Build the category and severity choices from the API's metadata.
  document.getElementById('report-categories').innerHTML = meta.hazard_categories.map(({ value, label }, i) => `
    <input type="radio" class="btn-check" name="category" id="cat-${value}" value="${value}" ${i === 0 ? 'checked' : ''}>
    <label class="btn btn-outline-secondary" for="cat-${value}">
      <i class="bi ${(HAZARD_STYLES[value] ?? HAZARD_STYLES.other).icon}"></i> ${escapeHtml(label)}
    </label>`).join('');
  document.getElementById('report-severity').innerHTML = meta.hazard_severities.map(({ value, label }) => `
    <input type="radio" class="btn-check" name="severity" id="sev-${value}" value="${value}" ${value === 2 ? 'checked' : ''}>
    <label class="btn btn-outline-danger" for="sev-${value}">${escapeHtml(label)}</label>`).join('');

  function placeMarker(latlng) {
    const category = form.elements.category.value;
    if (!marker) {
      marker = L.marker(latlng, { draggable: true, icon: hazardIcon(category, 3), zIndexOffset: 2000 }).addTo(map);
      marker.on('dragend', () => describeLocation(marker.getLatLng()));
    }
    marker.setLatLng(latlng);
    describeLocation(latlng);
  }

  /** Open the form and shift the map so the marker isn't hidden behind it. */
  function openForm(latlng) {
    placeMarker(latlng);
    map.setView(latlng, Math.max(map.getZoom(), 17), { animate: false });
    map.panBy([0, map.getSize().y * 0.3], { animate: false });
    panels.open('panel-report');
  }

  function describeLocation({ lat, lng }) {
    locationText.innerHTML = `Location: ${lat.toFixed(5)}, ${lng.toFixed(5)}
      <span class="text-muted">(drag the marker to adjust)</span>`;
  }

  function removeMarker() {
    marker?.remove();
    marker = null;
  }

  /** Entry point: the red button. */
  function start() {
    submitted = false;
    enterMode(map, {
      name: 'report',
      hint: 'Tap the map where the hazard is',
      onMapClick: (event) => {
        exitMode(map);
        openForm(event.latlng);
      },
    });
    // If we already know where the user is, offer that spot straight away.
    if (userMarker.latlng) {
      exitMode(map);
      openForm(userMarker.latlng);
    } else {
      getPosition().then(({ lat, lng }) => {
        if (!marker) map.panTo([lat, lng]);
      }).catch(() => { /* fine: the user can still tap the map */ });
    }
  }

  // Changing the category updates the preview marker's icon.
  form.addEventListener('change', (event) => {
    if (event.target.name === 'category' && marker) marker.setIcon(hazardIcon(event.target.value, 3));
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!marker) {
      toast('Tap the map to choose a location first.', 'warning');
      return;
    }
    const { lat, lng } = marker.getLatLng();
    const report = {
      category: form.elements.category.value,
      severity: Number(form.elements.severity.value),
      description: document.getElementById('report-description').value.trim(),
      lat,
      lng,
    };
    const button = document.getElementById('report-submit');
    button.disabled = true;
    try {
      await api.reportHazard(report);
      toast('Hazard reported - thank you!', 'success');
      hazards.refresh();
      finish();
    } catch (err) {
      if (err.isNetworkError) {
        enqueue(report);
        toast('No connection - report saved and will be sent automatically.', 'warning', 5000);
        finish();
      } else {
        toast(err.message, 'danger');
      }
    } finally {
      button.disabled = false;
    }
  });

  function finish() {
    submitted = true;
    form.reset();
    panels.close('panel-report');
  }

  // Closing the panel without submitting cancels the report.
  panelEl.addEventListener('hidden.bs.offcanvas', () => {
    removeMarker();
    if (!submitted) locationText.textContent = 'Location: tap the map';
  });

  // Send any reports queued while offline.
  async function sendQueued() {
    if (!pendingCount()) return;
    const sent = await flush(api.reportHazard);
    if (sent) {
      toast(`Sent ${sent} report(s) saved while offline.`, 'success');
      hazards.refresh();
    }
  }
  window.addEventListener('online', sendQueued);
  sendQueued();

  return { start };
}
