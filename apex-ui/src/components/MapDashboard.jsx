/**
 * MapDashboard — Core Mapbox GL JS map
 * Dark-mode with real-time camera markers and SSE-driven motion alerts.
 */

import { useEffect, useRef, useState, useCallback } from "react";
import mapboxgl from "mapbox-gl";
import { getCamerasGeoJSON, startWatchman } from "../services/apexApi";

const RAW_TOKEN = import.meta.env.VITE_MAPBOX_TOKEN || "";
mapboxgl.accessToken = RAW_TOKEN;

const MAP_STYLE = "mapbox://styles/mapbox/dark-v11";
const NO_TOKEN = !RAW_TOKEN || RAW_TOKEN.startsWith("your_");

// ── Placeholder when no token configured ─────────────────────────
function MapPlaceholder({ online }) {
  return (
    <div className="apex-map" style={{
      display: "flex", alignItems: "center", justifyContent: "center",
      flexDirection: "column", gap: 16,
    }}>
      <span style={{ fontSize: 56, opacity: 0.15 }}>🗺</span>
      <div style={{ color: "var(--accent-cyan)", fontWeight: 700, fontSize: 15, letterSpacing: "0.06em" }}>
        MAPBOX TOKEN REQUIRED
      </div>
      <div style={{ color: "var(--text-secondary)", fontSize: 12, textAlign: "center", maxWidth: 340, lineHeight: 1.8 }}>
        Add your public token to{" "}
        <code style={{ color: "var(--accent-amber)", background: "rgba(255,179,64,0.1)", padding: "2px 6px", borderRadius: 4 }}>
          apex-ui/.env
        </code>
        <br />
        <code style={{ color: "var(--text-muted)" }}>VITE_MAPBOX_TOKEN=pk.eyJ1...</code>
      </div>
      {online === false && (
        <div style={{ color: "var(--accent-red)", fontWeight: 700, marginTop: 12, letterSpacing: "0.12em" }}>
          ⚠ WORKER OFFLINE
        </div>
      )}
    </div>
  );
}

// ── Main Map Component ────────────────────────────────────────────
function MapCore({ online, motionEvents, onCameraSelect }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const popupRef = useRef(null);
  const [loaded, setLoaded] = useState(false);

  // Initialise map
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: MAP_STYLE,
      center: [0, 20],
      zoom: 2,
      projection: "globe",
      attributionControl: false,
    });

    map.addControl(new mapboxgl.NavigationControl({ showCompass: false }), "top-left");
    map.addControl(new mapboxgl.AttributionControl({ compact: true }), "bottom-right");

    map.on("load", () => {
      // ── Camera source (clustered) ──────────────────────────
      map.addSource("cameras", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
        cluster: true,
        clusterMaxZoom: 10,
        clusterRadius: 40,
      });

      map.addLayer({
        id: "clusters",
        type: "circle",
        source: "cameras",
        filter: ["has", "point_count"],
        paint: {
          "circle-color": "rgba(0,209,255,0.25)",
          "circle-radius": ["step", ["get", "point_count"], 14, 10, 20, 50, 26],
          "circle-stroke-width": 1,
          "circle-stroke-color": "rgba(0,209,255,0.5)",
        },
      });

      map.addLayer({
        id: "cluster-count",
        type: "symbol",
        source: "cameras",
        filter: ["has", "point_count"],
        layout: {
          "text-field": "{point_count_abbreviated}",
          "text-font": ["DIN Offc Pro Medium", "Arial Unicode MS Bold"],
          "text-size": 11,
        },
        paint: { "text-color": "#00d1ff" },
      });

      map.addLayer({
        id: "camera-points",
        type: "circle",
        source: "cameras",
        filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-radius": 6,
          "circle-color": [
            "match", ["get", "status"],
            "active",   "#00ff9d",
            "inactive", "#ff3b5c",
            "#ffb340",
          ],
          "circle-stroke-width": 2,
          "circle-stroke-color": [
            "match", ["get", "status"],
            "active",   "rgba(0,255,157,0.35)",
            "inactive", "rgba(255,59,92,0.35)",
            "rgba(255,179,64,0.35)",
          ],
        },
      });

      // ── Camera click → popup ───────────────────────────────
      map.on("click", "camera-points", (e) => {
        const props = e.features[0].properties;
        const coords = e.features[0].geometry.coordinates.slice();
        if (popupRef.current) popupRef.current.remove();

        const popup = new mapboxgl.Popup({ className: "cam-popup", maxWidth: "260px" })
          .setLngLat(coords)
          .setHTML(`
            <div class="popup-ip">${props.ip}:${props.port}</div>
            <div class="popup-status ${props.status}">${(props.status || "unknown").toUpperCase()}</div>
            <div style="font-size:10px;color:var(--text-muted);margin-bottom:4px;">
              Source: ${(props.source || "?").toUpperCase()} &nbsp;|&nbsp;
              Last seen: ${props.last_seen ? new Date(props.last_seen).toLocaleTimeString() : "—"}
            </div>
            <div class="popup-action">
              <button class="popup-btn"
                onclick="window.__apexViewFeed('${props.cam_id}','${props.ip}','${props.port}','${props.rtsp_url || ""}','${props.status}','${props.source}')">
                📡 View Feed
              </button>
              <button class="popup-btn"
                onclick="window.__apexWatchman('${props.cam_id}','${props.rtsp_url || ""}')">
                👁 Watch
              </button>
            </div>
          `)
          .addTo(map);

        popupRef.current = popup;
      });

      map.on("mouseenter", "camera-points", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "camera-points", () => { map.getCanvas().style.cursor = ""; });

      setLoaded(true);
    });

    mapRef.current = map;
    return () => map.remove();
  }, []);

  // Popup global handlers
  useEffect(() => {
    window.__apexViewFeed = (camId, ip, port, rtspUrl, status, source) => {
      onCameraSelect?.({ cam_id: camId, ip_address: ip, port, rtsp_url: rtspUrl, status, source });
      popupRef.current?.remove();
    };

    window.__apexWatchman = async (camId, rtspUrl) => {
      try {
        await startWatchman(camId, rtspUrl);
        alert(`✅ Watchman started for ${camId.slice(0, 8)}…`);
      } catch (e) {
        alert(`❌ ${e.message}`);
      }
    };
  }, [onCameraSelect]);

  // Camera data refresh
  const refreshCameras = useCallback(async () => {
    if (!mapRef.current || !loaded) return;
    try {
      const geojson = await getCamerasGeoJSON();
      mapRef.current.getSource("cameras")?.setData(geojson);
    } catch { /* Worker offline — keep last cached data */ }
  }, [loaded]);

  useEffect(() => {
    refreshCameras();
    const id = setInterval(refreshCameras, 30_000);
    return () => clearInterval(id);
  }, [refreshCameras]);

  useEffect(() => {
    if (loaded && motionEvents.length > 0) refreshCameras();
  }, [motionEvents, loaded, refreshCameras]);

  return (
    <div className="apex-map">
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      {online === false && (
        <div className="offline-overlay">
          <span style={{ fontSize: 48, opacity: 0.3 }}>⚠</span>
          <div className="offline-overlay-title">WORKER OFFLINE</div>
          <div className="offline-overlay-sub">
            Last-known camera positions retained. Reconnecting…
          </div>
        </div>
      )}
    </div>
  );
}

// ── Export (token-aware wrapper) ──────────────────────────────────
export default function MapDashboard(props) {
  return NO_TOKEN ? <MapPlaceholder online={props.online} /> : <MapCore {...props} />;
}
