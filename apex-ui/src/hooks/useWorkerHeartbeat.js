/**
 * useWorkerHeartbeat — polls /health every N seconds.
 * Returns { online, lastSeen, workerInfo }.
 * Sets online=false after 30s of silence.
 */

import { useState, useEffect, useCallback, useRef } from "react";
import { getHealth } from "../services/apexApi";

const INTERVAL_MS = parseInt(import.meta.env.VITE_HEARTBEAT_INTERVAL_MS || "10000");
const OFFLINE_TIMEOUT_MS = 30000;

export function useWorkerHeartbeat() {
  const [online, setOnline] = useState(null); // null = unknown (initial)
  const [lastSeen, setLastSeen] = useState(null);
  const [workerInfo, setWorkerInfo] = useState(null);
  const offlineTimer = useRef(null);

  const ping = useCallback(async () => {
    try {
      const data = await getHealth();
      setOnline(true);
      setLastSeen(new Date());
      setWorkerInfo(data);

      // Reset offline timer
      clearTimeout(offlineTimer.current);
      offlineTimer.current = setTimeout(() => setOnline(false), OFFLINE_TIMEOUT_MS);
    } catch {
      setOnline(false);
    }
  }, []);

  useEffect(() => {
    ping();
    const id = setInterval(ping, INTERVAL_MS);
    return () => {
      clearInterval(id);
      clearTimeout(offlineTimer.current);
    };
  }, [ping]);

  return { online, lastSeen, workerInfo };
}
