/**
 * useSSE — subscribes to the Worker Node SSE stream.
 * Returns { events, motionEvents, detections }.
 */

import { useState, useEffect, useRef } from "react";
import { createEventStream } from "../services/apexApi";

export function useSSE() {
  const [detections, setDetections] = useState([]);
  const [motionEvents, setMotionEvents] = useState([]);
  const [connected, setConnected] = useState(false);
  const esRef = useRef(null);

  useEffect(() => {
    const es = createEventStream(
      (event) => {
        setConnected(true);
        if (event.type === "detection") {
          setDetections((prev) => [event.data, ...prev].slice(0, 200));
        } else if (event.type === "motion") {
          setMotionEvents((prev) => [event.data, ...prev].slice(0, 500));
        }
      },
      () => setConnected(false)
    );

    esRef.current = es;

    es.addEventListener("open", () => setConnected(true));

    return () => {
      es.close();
      setConnected(false);
    };
  }, []);

  return { detections, motionEvents, connected };
}
