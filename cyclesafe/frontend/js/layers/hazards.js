/**
 * Hazard layer: crowd-sourced reports with "still there / gone" voting.
 */
/* global L */
import { api } from '../api.js';
import { HAZARD_MIN_ZOOM } from '../config.js';
import { autoRefresh } from '../map.js';
import { HAZARD_STYLES } from '../theme.js';
import { escapeHtml, timeAgo, toast } from '../ui.js';

// Remember which hazards this device already voted on (one vote each).
const VOTES_KEY = 'cyclesafe:votes';
const loadVotes = () => JSON.parse(localStorage.getItem(VOTES_KEY) ?? '{}');
const saveVote = (id, vote) => localStorage.setItem(VOTES_KEY, JSON.stringify({ ...loadVotes(), [id]: vote }));

export function hazardIcon(category, severity = 2) {
  const style = HAZARD_STYLES[category] ?? HAZARD_STYLES.other;
  const size = 24 + severity * 4; // more severe = bigger marker
  return L.divIcon({
    className: '',
    iconSize: [size, size],
    html: `<div class="hazard-icon sev-${severity}" style="width:${size}px;height:${size}px;background:${style.color}">
             <i class="bi ${style.icon}"></i></div>`,
  });
}

/** Popup content as a DOM element, so we can attach click handlers safely. */
function buildPopup(feature, onVote) {
  const p = feature.properties;
  const voted = loadVotes()[feature.id];
  const container = document.createElement('div');
  container.innerHTML = `
    <strong>${escapeHtml(p.category_label)}</strong>
    <span class="badge text-bg-secondary ms-1">${escapeHtml(p.severity_label)}</span>
    ${p.description ? `<p class="mb-1 mt-1">${escapeHtml(p.description)}</p>` : ''}
    <div class="small text-muted">
      Reported ${timeAgo(p.created_at)}${p.lane_name ? ` on ${escapeHtml(p.lane_name)}` : ''}<br>
      ${p.confirmations} confirmation(s)
    </div>
    <div class="popup-actions">
      <button class="btn btn-sm btn-outline-danger" data-vote="confirm">Still there</button>
      <button class="btn btn-sm btn-outline-success" data-vote="dismiss">It's gone</button>
    </div>
    ${voted ? '<div class="small text-muted mt-1">Thanks, you already voted.</div>' : ''}`;

  container.querySelectorAll('[data-vote]').forEach((button) => {
    button.disabled = Boolean(voted);
    button.addEventListener('click', () => onVote(feature.id, button.dataset.vote));
  });
  return container;
}

export function createHazardLayer(map) {
  const layer = L.geoJSON(null, {
    pointToLayer: (feature, latlng) => L.marker(latlng, {
      icon: hazardIcon(feature.properties.category, feature.properties.severity),
      title: feature.properties.category_label,
    }),
    onEachFeature: (feature, marker) => marker.bindPopup(() => buildPopup(feature, vote)),
  }).addTo(map);

  const refresh = autoRefresh(map, async (isStale) => {
    if (!map.hasLayer(layer) || map.getZoom() < HAZARD_MIN_ZOOM) {
      layer.clearLayers();
      return;
    }
    // Pad the box a little so hazards just off-screen are already loaded.
    const geojson = await api.hazards(map.getBounds().pad(0.2).toBBoxString());
    if (isStale()) return;
    layer.clearLayers();
    layer.addData(geojson);
  });

  async function vote(id, kind) {
    try {
      const updated = kind === 'confirm' ? await api.confirmHazard(id) : await api.dismissHazard(id);
      saveVote(id, kind);
      toast(kind === 'confirm' ? 'Thanks - hazard confirmed.' : 'Thanks - noted as cleared.', 'success');
      map.closePopup();
      if (updated.properties.resolved) toast('Hazard removed from the map.', 'success');
      refresh();
    } catch (err) {
      toast(err.message, 'danger');
    }
  }

  return { layer, refresh };
}
