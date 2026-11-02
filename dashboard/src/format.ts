import type { Label } from "./api/client";

export const LABEL_NAMES: Record<Label, string> = {
  person: "Personne",
  car: "Voiture",
  truck: "Camion",
  motorcycle: "Moto",
  bus: "Bus",
};

const dateTime = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "short",
  timeStyle: "medium",
});

export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso));
}

export function formatConfidence(confidence: number): string {
  return `${Math.round(confidence * 100)} %`;
}

/** Délai entre la détection au fog et l'arrivée au cloud (grand après une coupure réseau). */
export function formatDelay(detectedAt: string, receivedAt: string): string {
  const seconds = Math.max(0, (Date.parse(receivedAt) - Date.parse(detectedAt)) / 1000);
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ${Math.round(seconds % 60)} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** Valeur d'un <input type="datetime-local"> (heure locale) → ISO 8601 UTC pour l'API. */
export function localInputToUtc(value: string): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}
