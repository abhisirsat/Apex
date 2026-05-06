/**
 * PlateLog — Right-panel ALPR detection log
 * Shows rolling list of detected plates from SSE stream.
 */

import { formatDistanceToNow } from "date-fns";

function confClass(c) {
  if (c >= 0.8) return "high";
  if (c >= 0.5) return "med";
  return "low";
}

export default function PlateLog({ detections }) {
  return (
    <div className="panel-content">
      <div className="section-header">
        <span className="section-title">ALPR Detections</span>
        <span className="section-count">{detections.length}</span>
      </div>

      {detections.length === 0 ? (
        <div className="empty-state">
          <span className="empty-icon" style={{ fontSize: 28 }}>🔍</span>
          <span>No plates detected yet</span>
          <span style={{ fontSize: 10 }}>Watchman is monitoring...</span>
        </div>
      ) : (
        detections.map((d, i) => (
          <div key={d.det_id || i} className="det-card">
            <span className="det-plate">{d.plate_number}</span>
            <div className="det-meta">
              <span className={`det-conf ${confClass(d.confidence)}`}>
                {(d.confidence * 100).toFixed(0)}%
              </span>
              <span className="det-time">
                {d.detected_at
                  ? formatDistanceToNow(new Date(d.detected_at), { addSuffix: true })
                  : "—"}
              </span>
            </div>
          </div>
        ))
      )}
    </div>
  );
}
