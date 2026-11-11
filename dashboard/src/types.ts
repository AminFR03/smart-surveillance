export type EventType = "loitering" | "intrusion" | "violence" | "vehicle_theft";
export type Severity = "info" | "suspect" | "critical";

export interface AlertEvent {
  schema_version: number;
  event_id: string;
  site: string;
  hub_node: string;
  event_type: EventType;
  severity: Severity;
  score: number;
  reasons: string[];
  cameras: string[];
  track_ids: number[];
  zone: string;
  detected_at: string;
  keyframes_jpeg_base64: string[];
  clip_available: boolean;
}

