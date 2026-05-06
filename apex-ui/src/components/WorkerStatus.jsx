/**
 * WorkerStatus — Header badge for Command Node
 * Shows ONLINE / OFFLINE / CONNECTING with live Watchman stats.
 */

import { useWorkerHeartbeat } from "../hooks/useWorkerHeartbeat";
import { formatDistanceToNow } from "date-fns";

export default function WorkerStatus() {
  const { online, lastSeen, workerInfo } = useWorkerHeartbeat();

  const label =
    online === null ? "CONNECTING" : online ? "WORKER ONLINE" : "WORKER OFFLINE";

  const cls =
    online === null ? "unknown" : online ? "online" : "offline";

  return (
    <div className="worker-badge-group" style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <div className={`worker-badge ${cls}`}>
        <span className="badge-dot" />
        {label}
      </div>

      {online && workerInfo && (
        <div className="apex-stat" style={{ minWidth: 80 }}>
          <span className="apex-stat-label">Watchman</span>
          <span className="apex-stat-value cyan">
            {workerInfo.watchman_active}/{workerInfo.watchman_limit}
          </span>
        </div>
      )}

      {lastSeen && (
        <div className="apex-stat" style={{ minWidth: 80 }}>
          <span className="apex-stat-label">Last Ping</span>
          <span className="apex-stat-value" style={{ fontSize: 11 }}>
            {formatDistanceToNow(lastSeen, { addSuffix: true })}
          </span>
        </div>
      )}
    </div>
  );
}
