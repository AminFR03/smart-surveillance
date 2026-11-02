// Client de l'API d'alertes (contracts/openapi.yaml).

export const LABELS = ["person", "car", "truck", "motorcycle", "bus"] as const;
export type Label = (typeof LABELS)[number];

export interface Alert {
  event_id: string;
  site: string;
  camera_id: string;
  fog_node: string;
  label: Label;
  confidence: number;
  bbox: [number, number, number, number];
  detected_at: string;
  received_at: string;
  photo_url: string;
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
  label?: Label | "";
  from?: string;
  to?: string;
}

export interface PageRequest {
  limit: number;
  offset: number;
}

export type LoadAlerts = (filters: AlertFilters, page: PageRequest) => Promise<AlertPage>;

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
    if (value) params.set(key, String(value).trim());
  }
  params.set("limit", String(page.limit));
  params.set("offset", String(page.offset));
  return `${base}/alerts?${params.toString()}`;
}

export function photoUrl(alert: Alert, base = API_BASE): string {
  return `${base}${alert.photo_url}`;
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

export const fetchAlerts: LoadAlerts = (filters, page) => createAlertsLoader()(filters, page);
