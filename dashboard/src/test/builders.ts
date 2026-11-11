import type { Alert, AlertPage, SeverityCounts } from "../api/client";

let counter = 0;

export function anAlert(overrides: Partial<Alert> = {}): Alert {
  counter += 1;
  const id = `00000000-0000-4000-8000-${String(counter).padStart(12, "0")}`;
  return {
    event_id: id,
    site: "parking-nord",
    hub_node: "hub-1",
    event_type: "loitering",
    severity: "suspect",
    score: 35,
    reasons: ["loitering_near_car", "night"],
    cameras: ["cam-01", "cam-02"],
    track_ids: [12],
    zone: "zone-b",
    detected_at: "2026-11-20T22:14:03Z",
    received_at: "2026-11-20T22:14:04Z",
    keyframe_urls: [`/alerts/${id}/keyframes/0`],
    clip_available: false,
    ...overrides,
  };
}

export function aCriticalFight(overrides: Partial<Alert> = {}): Alert {
  return anAlert({
    event_type: "violence",
    severity: "critical",
    score: 70,
    reasons: ["fight", "night"],
    ...overrides,
  });
}

export function aPage(items: Alert[], overrides: Partial<AlertPage> = {}): AlertPage {
  return { items, total: items.length, limit: 20, offset: 0, ...overrides };
}

export function someCounts(overrides: Partial<SeverityCounts> = {}): SeverityCounts {
  return { critical: 0, suspect: 0, info: 0, ...overrides };
}
