/**
 * Ride mode - live hazard geofencing.
 *
 * While riding we follow the GPS position and, every RIDE_RECHECK_M metres
 * (or RIDE_RECHECK_MS milliseconds), ask PostGIS for active hazards within
 * GEOFENCE_RADIUS_M (an ST_DWithin query). Each *new* hazard triggers:
 *   - a red banner        - phone vibration
 *   - a spoken warning    - a system notification if the app is in the background
 * The Screen Wake Lock API keeps the display on so the map stays visible.
 */
/* global L */
import { api } from '../api.js';
import { GEOFENCE_RADIUS_M, RIDE_RECHECK_M, RIDE_RECHECK_MS } from '../config.js';
import { formatDistance, toast } from '../ui.js';

export function initRide({ map, userMarker }) {
  const button = document.getElementById('btn-ride');
  const banner = document.getElementById('ride-alert');
  const alerted = new Set(); // hazard ids we've already warned about this ride
  let watchId = null;
  let wakeLock = null;
  let lastCheck = { latlng: null, time: 0 };
  let bannerTimer;

  const isRiding = () => watchId !== null;

  async function start() {
    if (!('geolocation' in navigator)) {
      toast('Location is not available on this device.', 'danger');
      return;
    }
    watchId = navigator.geolocation.watchPosition(onPosition, onError, {
      enableHighAccuracy: true,
      maximumAge: 5000,
      timeout: 20000,
    });
    button.classList.add('active');
    toast(`Ride mode on - you'll be warned about hazards within ${GEOFENCE_RADIUS_M} m.`, 'success');
    await requestWakeLock();
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission().catch(() => {});
    }
  }

  function stop() {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
    wakeLock?.release().catch(() => {});
    wakeLock = null;
    alerted.clear();
    lastCheck = { latlng: null, time: 0 };
    button.classList.remove('active');
    toast('Ride mode off.');
  }

  async function onPosition({ coords }) {
    const latlng = L.latLng(coords.latitude, coords.longitude);
    userMarker.update(latlng, coords.accuracy);
    map.setView(latlng, Math.max(map.getZoom(), 16), { animate: true });

    const movedFar = !lastCheck.latlng || map.distance(latlng, lastCheck.latlng) > RIDE_RECHECK_M;
    const waitedLong = Date.now() - lastCheck.time > RIDE_RECHECK_MS;
    if (!movedFar && !waitedLong) return;

    lastCheck = { latlng, time: Date.now() };
    try {
      const nearby = await api.nearbyHazards(latlng.lat, latlng.lng, GEOFENCE_RADIUS_M);
      const fresh = nearby.features.filter((feature) => !alerted.has(feature.id));
      fresh.forEach((feature) => alerted.add(feature.id));
      if (fresh.length) warn(fresh[0].properties, fresh.length - 1); // results are nearest-first
    } catch (err) {
      console.warn('Hazard check failed', err); // keep riding; try again next fix
    }
  }

  function onError(err) {
    if (err.code === err.PERMISSION_DENIED) {
      toast('Location permission is needed for ride mode.', 'danger');
      stop();
    }
  }

  function warn(hazard, othersCount) {
    const distance = formatDistance(hazard.distance_m);
    const message = `${hazard.category_label} ahead - ${distance}`;

    banner.textContent = othersCount ? `${message} (+${othersCount} more)` : message;
    banner.classList.remove('d-none');
    clearTimeout(bannerTimer);
    bannerTimer = setTimeout(() => banner.classList.add('d-none'), 7000);

    navigator.vibrate?.([300, 150, 300]);

    if ('speechSynthesis' in window) {
      speechSynthesis.speak(new SpeechSynthesisUtterance(`Caution. ${hazard.category_label}, ${distance} ahead.`));
    }

    // Phones only show notifications from the service worker.
    if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
      navigator.serviceWorker?.ready
        .then((registration) => registration.showNotification('CycleSafe hazard', { body: message, tag: 'hazard' }))
        .catch(() => {});
    }
  }

  async function requestWakeLock() {
    try {
      wakeLock = await navigator.wakeLock?.request('screen');
    } catch {
      wakeLock = null; // unsupported or refused - not essential
    }
  }

  // The browser drops the wake lock when the tab is hidden; take it back.
  document.addEventListener('visibilitychange', () => {
    if (isRiding() && document.visibilityState === 'visible') requestWakeLock();
  });

  button.addEventListener('click', () => (isRiding() ? stop() : start()));
}
