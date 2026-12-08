/**
 * Small, reusable UI helpers: toasts, panels, banners, formatting and
 * geolocation. Nothing in here knows about hazards or lanes.
 */
/* global bootstrap */

/**
 * Escape text before putting it into HTML. Hazard descriptions are typed by
 * the public, so inserting them raw would allow script injection (XSS).
 */
export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
  ));
}

export function toast(message, variant = 'dark', delay = 3500) {
  const element = document.createElement('div');
  element.className = `toast align-items-center text-bg-${variant} border-0`;
  element.role = 'status';
  element.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">${escapeHtml(message)}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
    </div>`;
  document.getElementById('toasts').append(element);
  element.addEventListener('hidden.bs.toast', () => element.remove());
  new bootstrap.Toast(element, { delay }).show();
}

/** Open / close the bottom-sheet panels (Bootstrap "offcanvas"). */
export const panels = {
  open: (id) => bootstrap.Offcanvas.getOrCreateInstance(document.getElementById(id)).show(),
  close: (id) => bootstrap.Offcanvas.getOrCreateInstance(document.getElementById(id)).hide(),
};

/** The dark banner at the top used while picking points on the map. */
export function showHint(text, { buttonLabel = 'Cancel', onButton } = {}) {
  const hint = document.getElementById('mode-hint');
  const button = document.getElementById('mode-hint-cancel');
  document.getElementById('mode-hint-text').textContent = text;
  button.textContent = buttonLabel;
  button.onclick = onButton ?? null;
  hint.classList.remove('d-none');
}

export function hideHint() {
  document.getElementById('mode-hint').classList.add('d-none');
}

export function formatDistance(metres) {
  if (metres == null) return '';
  return metres < 1000 ? `${Math.round(metres)} m` : `${(metres / 1000).toFixed(1)} km`;
}

const relativeTime = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

export function timeAgo(isoDate) {
  const minutes = Math.round((new Date(isoDate) - Date.now()) / 60000);
  if (Math.abs(minutes) < 60) return relativeTime.format(minutes, 'minute');
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 48) return relativeTime.format(hours, 'hour');
  return relativeTime.format(Math.round(hours / 24), 'day');
}

export function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/** Promise wrapper around the callback-based Geolocation API. */
export function getPosition(options = { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 }) {
  return new Promise((resolve, reject) => {
    if (!('geolocation' in navigator)) {
      reject(new Error('Location is not supported on this device'));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: coords.latitude, lng: coords.longitude, accuracy: coords.accuracy }),
      (err) => reject(new Error(err.code === err.PERMISSION_DENIED
        ? 'Location permission was denied'
        : 'Could not get your location')),
      options,
    );
  });
}
