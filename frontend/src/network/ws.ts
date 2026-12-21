import type { RangeEvent } from "@/types/range";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

// The backend is Python and may serialize snake_case. Accept both spellings so
// a naming choice on either side does not silently drop events.
function readNumber(
  record: Record<string, unknown>,
  key: string,
  snakeKey = key
): number | null {
  const value = record[key] ?? record[snakeKey];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/**
 * Validate one decoded WebSocket frame. Returns `null` for frames that are not
 * a complete, known range event, so callers can ignore them.
 */
export function parseRangeEvent(data: unknown): RangeEvent | null {
  if (!isRecord(data)) return null;

  switch (data.type) {
    case "hello": {
      const connectedAt = readNumber(data, "connectedAt", "connected_at");
      return connectedAt === null ? null : { type: "hello", connectedAt };
    }

    case "person_detected": {
      const distanceCm = readNumber(data, "distanceCm", "distance_cm");
      const backoffSeconds = readNumber(data, "backoffSeconds", "backoff_seconds");
      const timestamp = readNumber(data, "timestamp");

      if (distanceCm === null || backoffSeconds === null || timestamp === null) {
        return null;
      }

      return { type: "person_detected", distanceCm, backoffSeconds, timestamp };
    }

    case "cooldown_ended": {
      const timestamp = readNumber(data, "timestamp");

      if (typeof data.ready !== "boolean" || timestamp === null) return null;

      return { type: "cooldown_ended", ready: data.ready, timestamp };
    }

    default:
      return null;
  }
}
