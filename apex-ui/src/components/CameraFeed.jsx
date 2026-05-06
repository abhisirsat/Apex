/**
 * CameraFeed — Lazy-load RTSP viewer modal
 * Only spawns the connection when user explicitly clicks "View Feed".
 * Bandwidth & CPU conservation: no passive streaming.
 */

import { X, Camera, Radio } from "lucide-react";

export default function CameraFeed({ camera, onClose }) {
  if (!camera) return null;

  return (
    <div className="feed-overlay" onClick={onClose}>
      <div className="feed-modal" onClick={(e) => e.stopPropagation()}>
        <div className="feed-header">
          <span className="feed-title">
            📡 {camera.ip_address}:{camera.port}
          </span>
          <button className="feed-close" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="feed-placeholder" style={{ position: "relative", overflow: "hidden" }}>
          <div className="feed-scan-line" />
          <Camera size={36} style={{ opacity: 0.2 }} />
          <span style={{ fontSize: 11, opacity: 0.5 }}>
            {camera.rtsp_url || `rtsp://${camera.ip_address}:${camera.port}/live`}
          </span>
          <span style={{ fontSize: 10, color: "var(--accent-amber)", opacity: 0.7 }}>
            ⚠ Live RTSP proxying requires Worker-side HLS transcoding
          </span>
        </div>

        <div style={{ marginTop: 14, display: "flex", gap: 10, alignItems: "center" }}>
          <Radio size={12} style={{ color: "var(--accent-cyan)" }} />
          <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-secondary)" }}>
            Source: {camera.source?.toUpperCase() || "MANUAL"} &nbsp;|&nbsp;
            Status: <span style={{ color: camera.status === "active" ? "var(--accent-green)" : "var(--accent-amber)" }}>
              {camera.status?.toUpperCase()}
            </span>
          </span>
        </div>
      </div>
    </div>
  );
}
