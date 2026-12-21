import { useEffect, useRef, useState } from "react";
import { parseRangeEvent } from "@/network/ws";
import {
  RANGE_RECONNECT_MAX_MS,
  RANGE_RECONNECT_MS,
  RANGE_SOCKET_ENABLED,
} from "@/config/env";
import type {
  RangeCooldownEndedEvent,
  RangePersonDetectedEvent,
  RangeSocketStatus,
} from "@/types/range";

interface UseRangeSocketOptions {
  /** Keep the socket closed while `false`. Defaults to `RANGE_SOCKET_ENABLED`. */
  enabled?: boolean;
  onCooldownEnded?: (event: RangeCooldownEndedEvent) => void;
}

/**
 * Subscribe to the person-range sensor WebSocket.
 *
 * Reconnects with exponential backoff after a drop. Callbacks are read from a
 * ref, so passing inline functions does not tear down the connection.
 */
export function useRangeSocket(
  url: string,
  onPersonDetected?: (event: RangePersonDetectedEvent) => void,
  { enabled = RANGE_SOCKET_ENABLED, onCooldownEnded }: UseRangeSocketOptions = {}
): RangeSocketStatus {
  const [status, setStatus] = useState<RangeSocketStatus>(
    enabled ? "connecting" : "closed"
  );

  const handlersRef = useRef({ onPersonDetected, onCooldownEnded });
  handlersRef.current = { onPersonDetected, onCooldownEnded };

  useEffect(() => {
    if (!enabled) {
      setStatus("closed");
      return;
    }

    let socket: WebSocket | null = null;
    let reconnectTimer: number | undefined;
    let attempt = 0;
    let disposed = false;

    function scheduleReconnect() {
      if (disposed) return;

      const delay = Math.min(RANGE_RECONNECT_MS * 2 ** attempt, RANGE_RECONNECT_MAX_MS);
      attempt += 1;
      reconnectTimer = window.setTimeout(connect, delay);
    }

    function connect() {
      if (disposed) return;

      setStatus("connecting");

      const ws = new WebSocket(url);
      socket = ws;

      ws.onopen = () => {
        attempt = 0;
        setStatus("open");
      };

      ws.onmessage = (event) => {
        if (typeof event.data !== "string") return;

        let payload: unknown;

        try {
          payload = JSON.parse(event.data);
        } catch {
          return; // ignore non-JSON frames
        }

        const parsed = parseRangeEvent(payload);

        if (parsed?.type === "person_detected") {
          handlersRef.current.onPersonDetected?.(parsed);
        } else if (parsed?.type === "cooldown_ended") {
          handlersRef.current.onCooldownEnded?.(parsed);
        }
      };

      ws.onerror = () => ws.close();

      ws.onclose = () => {
        if (socket === ws) socket = null;

        setStatus("closed");
        scheduleReconnect();
      };
    }

    connect();

    return () => {
      disposed = true;
      window.clearTimeout(reconnectTimer);

      const ws = socket;
      socket = null;

      if (!ws) return;

      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;

      // Calling close() while CONNECTING logs "WebSocket is closed before the
      // connection is established" (and happens on every StrictMode mount), so
      // let the handshake finish and close right after it opens.
      if (ws.readyState === WebSocket.CONNECTING) {
        ws.onopen = () => ws.close();
      } else if (ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [url, enabled]);

  return status;
}
