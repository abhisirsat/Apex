/**
 * Apex Platform — App.jsx
 * Root component: header bar + Mapbox dashboard + side panel
 */

import { useState } from "react";
import "./index.css";

import MapDashboard from "./components/MapDashboard";
import WorkerStatus from "./components/WorkerStatus";
import PlateLog from "./components/PlateLog";
import AlertPanel from "./components/AlertPanel";
import CameraFeed from "./components/CameraFeed";

import { useWorkerHeartbeat } from "./hooks/useWorkerHeartbeat";
import { useSSE } from "./hooks/useSSE";

const TABS = [
  { id: "plates", label: "Plates" },
  { id: "motion", label: "Motion" },
];

export default function App() {
  const { online, workerInfo } = useWorkerHeartbeat();
  const { detections, motionEvents, connected } = useSSE();
  const [activeTab, setActiveTab] = useState("plates");
  const [selectedCamera, setSelectedCamera] = useState(null);

  const totalCameras = workerInfo ? "…" : "—";

  return (
    <div className="apex-shell">
      {/* ── Header ────────────────────────────────────── */}
      <header className="apex-header">
        <div className="apex-logo">
          <div className="apex-logo-icon">
            <span style={{ fontSize: 14, fontWeight: 700, color: "var(--accent-cyan)" }}>▲</span>
          </div>
          APEX
        </div>

        <div className="apex-header-stats">
          <div className="apex-stat">
            <span className="apex-stat-label">Cameras</span>
            <span className="apex-stat-value cyan">{totalCameras}</span>
          </div>
          <div className="apex-stat">
            <span className="apex-stat-label">Detections</span>
            <span className="apex-stat-value green">{detections.length}</span>
          </div>
          <div className="apex-stat">
            <span className="apex-stat-label">Alerts</span>
            <span className="apex-stat-value" style={{ color: motionEvents.length > 0 ? "var(--accent-amber)" : "var(--text-muted)" }}>
              {motionEvents.length}
            </span>
          </div>
          <div className="apex-stat">
            <span className="apex-stat-label">Stream</span>
            <span className={`apex-stat-value ${connected ? "green" : "red"}`}>
              {connected ? "LIVE" : "OFFLINE"}
            </span>
          </div>
        </div>

        <div className="apex-header-spacer" />

        <WorkerStatus />
      </header>

      {/* ── Map (main area) ────────────────────────────── */}
      <MapDashboard
        online={online}
        motionEvents={motionEvents}
        onCameraSelect={setSelectedCamera}
      />

      {/* ── Side Panel ────────────────────────────────── */}
      <aside className="apex-panel">
        <div className="panel-tabs">
          {TABS.map((t) => (
            <button
              key={t.id}
              className={`panel-tab ${activeTab === t.id ? "active" : ""}`}
              onClick={() => setActiveTab(t.id)}
            >
              {t.label}
              {t.id === "plates" && detections.length > 0 && (
                <span style={{
                  marginLeft: 4,
                  background: "var(--accent-cyan)",
                  color: "var(--bg-void)",
                  borderRadius: 10,
                  padding: "0 5px",
                  fontSize: 9,
                  fontWeight: 700,
                }}>
                  {detections.length}
                </span>
              )}
            </button>
          ))}
        </div>

        {activeTab === "plates" && <PlateLog detections={detections} />}
        {activeTab === "motion" && <AlertPanel motionEvents={motionEvents} />}
      </aside>

      {/* ── Camera Feed Modal (lazy) ───────────────────── */}
      {selectedCamera && (
        <CameraFeed
          camera={selectedCamera}
          onClose={() => setSelectedCamera(null)}
        />
      )}
    </div>
  );
}
