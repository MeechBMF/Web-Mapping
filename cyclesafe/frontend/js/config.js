/**
 * App-wide settings. Change values here rather than hunting through code.
 */

// Where the Django API lives. '' means "same server as this page" (Caddy
// forwards /api/ to Django). For a Cordova build, which runs from the
// phone's file system, set it to your deployed URL, e.g.
// 'https://cyclesafe.northeurope.cloudapp.azure.com'
export const API_BASE = '';

export const START_VIEW = { center: [53.3498, -6.2603], zoom: 14 }; // Dublin

// Detailed layers are only requested when zoomed in far enough, so we never
// ask the server for every lane in the country at once.
export const LANE_MIN_ZOOM = 13;
export const AMENITY_MIN_ZOOM = 14;
export const HAZARD_MIN_ZOOM = 10;

// Ride mode (geofencing)
export const GEOFENCE_RADIUS_M = 150;   // warn about hazards this close
export const RIDE_RECHECK_M = 40;       // ...re-checking after moving this far
export const RIDE_RECHECK_MS = 15000;   // ...or after this long
