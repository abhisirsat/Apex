/**
 * Apex UI — API Service Layer
 * Centralized HTTP client for all Worker Node API calls.
 */

const BASE_URL = import.meta.env.VITE_WORKER_API_URL || "http://localhost:8000";
const TOKEN = import.meta.env.VITE_WORKER_BEARER_TOKEN || "";

const authHeaders = {
  "Content-Type": "application/json",
  Authorization: `Bearer ${TOKEN}`,
};

async function apexFetch(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: { ...authHeaders, ...(options.headers || {}) },
  });
  if (!res.ok) throw new Error(`Apex API ${res.status}: ${await res.text()}`);
  return res.json();
}

// ── Health ────────────────────────────────────────────────────
export const getHealth = () => apexFetch("/health");

// ── Cameras ───────────────────────────────────────────────────
export const getCamerasGeoJSON = () => apexFetch("/cameras/geojson");

export const getCamerasInBBox = (lonMin, latMin, lonMax, latMax) =>
  apexFetch(`/cameras?bbox=${lonMin},${latMin},${lonMax},${latMax}`);

export const startWatchman = (camId, rtspUrl) =>
  apexFetch(`/cameras/${camId}/watch`, {
    method: "POST",
    body: JSON.stringify({ cam_id: camId, rtsp_url: rtspUrl }),
  });

export const stopWatchman = (camId) =>
  apexFetch(`/cameras/${camId}/watch`, { method: "DELETE" });

export const getWatchmanStatus = () => apexFetch("/cameras/watchman/status");

// ── Detections ────────────────────────────────────────────────
export const getDetections = (params = {}) => {
  const qs = new URLSearchParams(params).toString();
  return apexFetch(`/detections${qs ? "?" + qs : ""}`);
};

// ── SSE Stream ────────────────────────────────────────────────
export function createEventStream(onEvent, onError) {
  const url = `${BASE_URL}/events/stream`;
  const es = new EventSource(url);

  es.onmessage = (e) => {
    try {
      const parsed = JSON.parse(e.data);
      onEvent(parsed);
    } catch {
      /* skip malformed */
    }
  };

  es.onerror = (e) => {
    if (onError) onError(e);
  };

  return es; // caller must call es.close() on cleanup
}
