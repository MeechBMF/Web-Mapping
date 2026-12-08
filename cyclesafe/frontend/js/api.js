/**
 * Thin client for the Django REST API.
 *
 * Every function returns a Promise (use with `await`). Errors are thrown as
 * ApiError so callers can tell "the server said no" (status 4xx/5xx) from
 * "we couldn't reach the server at all" (status 0 - offline or timed out).
 */
import { API_BASE } from './config.js';

const DEFAULT_TIMEOUT_MS = 15000;

export class ApiError extends Error {
  constructor(message, status, body = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }

  get isNetworkError() {
    return this.status === 0;
  }
}

/** Pull a readable message out of a DRF error response. */
function errorMessage(body, status) {
  if (!body) return `Request failed (${status})`;
  if (typeof body.detail === 'string') return body.detail;
  // Validation errors look like {"field": ["message", ...]}
  const [field, messages] = Object.entries(body)[0] ?? [];
  const message = Array.isArray(messages) ? messages[0] : messages;
  return field ? `${field}: ${message}` : `Request failed (${status})`;
}

async function request(path, { method = 'GET', params, body, timeout = DEFAULT_TIMEOUT_MS } = {}) {
  const url = new URL(`${API_BASE}/api/${path}`, window.location.origin);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value);
  }

  // AbortController lets us give up on slow requests instead of hanging.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (err) {
    throw new ApiError(err.name === 'AbortError' ? 'Request timed out' : 'You appear to be offline', 0);
  } finally {
    clearTimeout(timer);
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(data, response.status), response.status, data);
  return data;
}

export const api = {
  meta: () => request('meta/'),

  lanes: (bbox) => request('lanes/', { params: { bbox } }),

  hazards: (bbox) => request('hazards/', { params: { bbox } }),
  nearbyHazards: (lat, lng, radius) => request('hazards/nearby/', { params: { lat, lng, radius } }),
  reportHazard: (payload) => request('hazards/', { method: 'POST', body: payload }),
  confirmHazard: (id) => request(`hazards/${id}/confirm/`, { method: 'POST' }),
  dismissHazard: (id) => request(`hazards/${id}/dismiss/`, { method: 'POST' }),

  amenities: (bbox, kinds) => request('amenities/', { params: { bbox, kind: kinds?.join(',') } }),
  nearbyAmenities: (lat, lng, { kind, radius, limit } = {}) =>
    request('amenities/nearby/', { params: { lat, lng, kind, radius, limit } }),

  /** @param {Array<[number, number]>} coordinates  [[lng, lat], ...] */
  checkRoute: (coordinates) =>
    request('routes/check/', { method: 'POST', body: { coordinates }, timeout: 30000 }),
};
