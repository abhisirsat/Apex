/**
 * AlertPanel — Motion events log tab
 */

import { formatDistanceToNow } from "date-fns";

export default function AlertPanel({ motionEvents }) {
  return (
    <div className="panel-content">
      <div className="section-header">
        <span className="section-title">Motion Alerts</span>
        <span className="section-count">{motionEvents.length}</span>
      </div>

      {motionEvents.length === 0 ? (
        <div className="empty-state">
          <span className="empty-icon" style={{ fontSize: 28 }}>👁️</span>
          <span>No motion detected</span>
        </div>
      ) : (
        motionEvents.map((e, i) => (
          <div key={e.event_id || i} className="motion-card">
            <div className="motion-icon">⚡</div>
            <div className="motion-info">
              <div className="motion-cam">
                CAM {e.cam_id ? e.cam_id.slice(0, 8) + "…" : "?"}
              </div>
              <div className="motion-delta">
                Δ {(e.pixel_delta * 100).toFixed(1)}% pixel change
              </div>
            </div>
            <span style={{ fontSize: 10, color: "var(--text-muted)" }}>
              {e.triggered_at
                ? formatDistanceToNow(new Date(e.triggered_at), { addSuffix: true })
                : "—"}
            </span>
          </div>
        ))
      )}
    </div>
  );
}
