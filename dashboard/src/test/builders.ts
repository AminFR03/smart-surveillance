import type { Alert, AlertPage } from "../api/client";

let counter = 0;

export function anAlert(overrides: Partial<Alert> = {}): Alert {
  counter += 1;
  const id = `00000000-0000-4000-8000-${String(counter).padStart(12, "0")}`;
  return {
    event_id: id,
    site: "parking-nord",
    camera_id: "cam-01",
    fog_node: "fog-1",
    label: "person",
    confidence: 0.87,
    bbox: [120, 80, 340, 460],
    detected_at: "2026-11-01T12:25:03Z",
    received_at: "2026-11-01T12:25:04Z",
    photo_url: `/alerts/${id}/photo`,
    ...overrides,
  };
}

export function aPage(items: Alert[], overrides: Partial<AlertPage> = {}): AlertPage {
  return { items, total: items.length, limit: 20, offset: 0, ...overrides };
}
