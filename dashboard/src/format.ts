import type { EventType, Severity } from "./api/client";

export const EVENT_NAMES: Record<EventType, string> = {
  violence: "Violence",
  vehicle_theft: "Vol de véhicule",
  intrusion: "Intrusion",
  loitering: "Rôdeur",
};

export const SEVERITY_NAMES: Record<Severity, string> = {
  critical: "Critique",
  suspect: "Suspecte",
  info: "Info",
};

/** Ce que fait l'opérateur selon la gravité (docs/rules.md). */
export const SEVERITY_ACTIONS: Record<Severity, string> = {
  critical: "Sirène locale déclenchée — intervention immédiate",
  suspect: "À vérifier par un opérateur",
  info: "Journalisée, pas d'alarme",
};

/** Codes fixes des règles du fog-hub (contracts/alert-event.schema.json). */
export const REASON_NAMES: Record<string, string> = {
  loitering_near_car: "Rôde près d'une voiture",
  vehicle_tour: "Fait le tour de plusieurs voitures",
  restricted_zone: "Entre dans une zone interdite",
  vehicle_intrusion: "Reste collé à une voiture à l'arrêt",
  vehicle_theft: "Départ suspect d'un véhicule",
  fight: "Gestes violents entre personnes",
  person_down: "Personne au sol",
  vehicle_impact: "Choc entre une personne et un véhicule",
  night: "Pendant la nuit",
  multi_camera: "Vu par plusieurs caméras",
};

const BONUS_REASONS = new Set(["night", "multi_camera"]);

export function reasonName(code: string): string {
  return REASON_NAMES[code] ?? code;
}

export function isBonusReason(code: string): boolean {
  return BONUS_REASONS.has(code);
}

/** Seuils de gravité du score (contrat v2). */
export const SUSPECT_FROM = 30;
export const CRITICAL_FROM = 60;

const dateTime = new Intl.DateTimeFormat("fr-FR", { dateStyle: "short", timeStyle: "medium" });
const timeOnly = new Intl.DateTimeFormat("fr-FR", { timeStyle: "medium" });

export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso));
}

export function formatTime(iso: string): string {
  return timeOnly.format(new Date(iso));
}

/** « il y a 12 s », « il y a 3 min »… */
export function formatAgo(iso: string, now: number = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (seconds < 5) return "à l'instant";
  if (seconds < 60) return `il y a ${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `il y a ${hours} h`;
  return `il y a ${Math.floor(hours / 24)} j`;
}

/** Délai entre la détection au fog et l'arrivée au cloud (grand après une coupure réseau). */
export function formatDelay(detectedAt: string, receivedAt: string): string {
  const seconds = Math.max(0, (Date.parse(receivedAt) - Date.parse(detectedAt)) / 1000);
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ${Math.round(seconds % 60)} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** Au-delà de ce délai, l'alerte a sans doute attendu dans l'outbox (coupure réseau). */
export const OFFLINE_REPLAY_SECONDS = 30;

export function wasReplayed(detectedAt: string, receivedAt: string): boolean {
  return (Date.parse(receivedAt) - Date.parse(detectedAt)) / 1000 > OFFLINE_REPLAY_SECONDS;
}

/** Valeur d'un <input type="datetime-local"> (heure locale) → ISO 8601 UTC pour l'API. */
export function localInputToUtc(value: string): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}
