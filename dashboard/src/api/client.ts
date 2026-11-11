// Client de l'API d'alertes v2 (contracts/openapi.yaml, contracts/alert-event.schema.json).

export const EVENT_TYPES = ["violence", "vehicle_theft", "intrusion", "loitering"] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export const SEVERITIES = ["critical", "suspect", "info"] as const;
export type Severity = (typeof SEVERITIES)[number];

export interface Alert {
  event_id: string;
  site: string;
  hub_node: string;
  event_type: EventType;
  severity: Severity;
  score: number;
  reasons: string[];
  cameras: string[];
  track_ids: number[];
  zone: string | null;
  detected_at: string;
  received_at: string;
  keyframe_urls: string[];
  clip_available: boolean;
}

export interface AlertPage {
  items: Alert[];
  total: number;
  limit: number;
  offset: number;
}

export interface AlertFilters {
  site?: string;
  camera_id?: string;
  event_type?: EventType | "";
  severity?: Severity | "";
  zone?: string;
  min_score?: number;
  from?: string;
  to?: string;
}

export interface PageRequest {
  limit: number;
  offset: number;
}

export type LoadAlerts = (filters: AlertFilters, page: PageRequest) => Promise<AlertPage>;

/** Nombre d'alertes par gravité, toutes dates confondues. */
export type SeverityCounts = Record<Severity, number>;
export type LoadCounts = () => Promise<SeverityCounts>;

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function buildAlertsUrl(filters: AlertFilters, page: PageRequest, base = API_BASE): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value).trim());
  }
  params.set("limit", String(page.limit));
  params.set("offset", String(page.offset));
  return `${base}/alerts?${params.toString()}`;
}

export function keyframeUrl(alert: Alert, index: number, base = API_BASE): string {
  return `${base}${alert.keyframe_urls[index]}`;
}

export function createAlertsLoader(fetchFn: typeof fetch = fetch, base = API_BASE): LoadAlerts {
  return async (filters, page) => {
    const response = await fetchFn(buildAlertsUrl(filters, page, base), {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body = (await response.json()) as { detail?: unknown };
        if (typeof body.detail === "string") detail = body.detail;
      } catch {
        // corps non JSON : on garde le statut HTTP
      }
      throw new ApiError(response.status, detail || `HTTP ${response.status}`);
    }
    return (await response.json()) as AlertPage;
  };
}

/** Une requête légère par gravité (limit=1) : l'API renvoie le total. */
export function createCountsLoader(loadAlerts: LoadAlerts): LoadCounts {
  return async () => {
    const totals = await Promise.all(
      SEVERITIES.map((severity) => loadAlerts({ severity }, { limit: 1, offset: 0 })),
    );
    return Object.fromEntries(
      SEVERITIES.map((severity, index) => [severity, totals[index].total]),
    ) as SeverityCounts;
  };
}

export const fetchAlerts: LoadAlerts = (filters, page) => createAlertsLoader()(filters, page);
export const fetchCounts: LoadCounts = createCountsLoader(fetchAlerts);
