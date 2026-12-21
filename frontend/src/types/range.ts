/**
 * Wire format of the person-range sensor WebSocket.
 */

export interface RangeHelloEvent {
  type: "hello";
  connectedAt: number;
}

export interface RangePersonDetectedEvent {
  type: "person_detected";
  distanceCm: number;
  backoffSeconds: number;
  timestamp: number;
}

export interface RangeCooldownEndedEvent {
  type: "cooldown_ended";
  ready: boolean;
  timestamp: number;
}

export type RangeEvent =
  | RangeHelloEvent
  | RangePersonDetectedEvent
  | RangeCooldownEndedEvent;

export type RangeSocketStatus = "connecting" | "open" | "closed";
