// Caméras affichées en direct : flux MJPEG servis par les nœuds fog-edge.

export interface CameraFeed {
  id: string;
  /** Adresse du serveur de la caméra, sans « / » final : http://localhost:8101 */
  base: string;
  /**
   * Autres adresses possibles (les autres PC) : si le nœud de la caméra tombe, un autre nœud
   * la reprend et sert le flux chez lui, sur le même port.
   */
  fallbacks?: string[];
}

export interface CameraHealth {
  online: boolean;
  fps: number;
  /** Adresse qui a répondu, quand ce n'est pas `base` (caméra reprise par un autre PC). */
  servedBy?: string;
}

export type CheckHealth = (feed: CameraFeed) => Promise<CameraHealth>;

const ADDRESS_SEPARATOR = "|";
const HEALTH_TIMEOUT_MS = 1500;

export const DEFAULT_FEEDS: CameraFeed[] = [
  { id: "cam-01", base: "http://localhost:8101" },
  { id: "cam-02", base: "http://localhost:8102" },
  { id: "cam-03", base: "http://localhost:8103" },
];

/**
 * VITE_CAMERA_FEEDS="cam-01=http://192.168.1.20:8101,cam-02=..." ; vide = DEFAULT_FEEDS.
 * Plusieurs adresses par caméra, séparées par « | », essayées dans l'ordre :
 * "cam-02=http://pc2:8102|http://pc1:8102|http://pc3:8102".
 */
export function parseFeeds(value: string | undefined): CameraFeed[] {
  if (!value || !value.trim()) return DEFAULT_FEEDS;
  return value
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean)
    .map((entry) => {
      const [id, addresses] = entry.split("=", 2).map((part) => part.trim());
      const [base = "", ...fallbacks] = (addresses ?? "")
        .split(ADDRESS_SEPARATOR)
        .map((address) => address.trim().replace(/\/+$/, ""))
        .filter(Boolean);
      return fallbacks.length > 0 ? { id, base, fallbacks } : { id, base };
    })
    .filter((feed) => feed.id && feed.base);
}

export const CAMERA_FEEDS: CameraFeed[] = parseFeeds(import.meta.env.VITE_CAMERA_FEEDS);

/** `base` puis les adresses de secours, sans doublon. */
export function feedAddresses(feed: CameraFeed): string[] {
  return [...new Set([feed.base, ...(feed.fallbacks ?? [])])];
}

/** Flux MJPEG ; `servedBy` = l'adresse qui a répondu (caméra reprise par un autre PC). */
export function streamUrl(feed: CameraFeed, servedBy?: string): string {
  return `${servedBy ?? feed.base}/stream.mjpg`;
}

/**
 * Cherche la caméra à toutes ses adresses en même temps et garde la première en ligne,
 * dans l'ordre (le PC d'origine d'abord). Une seule adresse : un seul appel à `check`.
 */
export async function locateFeed(feed: CameraFeed, check: CheckHealth): Promise<CameraHealth> {
  const addresses = feedAddresses(feed);
  const results = await Promise.all(
    addresses.map((base) => check(base === feed.base ? feed : { id: feed.id, base })),
  );
  const index = results.findIndex((health) => health.online);
  if (index < 0) return { online: false, fps: 0 };
  const health = results[index];
  return index === 0 ? health : { ...health, servedBy: addresses[index] };
}

/** « 192.168.0.12 » à partir de « http://192.168.0.12:8102 ». */
export function hostOf(address: string): string {
  try {
    return new URL(address).hostname;
  } catch {
    return address;
  }
}

const LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]"];

/**
 * Vrai si le flux est sur « localhost » alors que la page est ouverte depuis un autre appareil
 * (ex. téléphone sur le dashboard cloud) : la vidéo reste sur le réseau du parking (fog).
 */
export function isLocalOnly(feed: CameraFeed, pageHost = window.location.hostname): boolean {
  let feedHost: string;
  try {
    feedHost = new URL(feed.base).hostname;
  } catch {
    return false;
  }
  return LOCAL_HOSTS.includes(feedHost) && !LOCAL_HOSTS.includes(pageHost);
}

/** Une caméra est en ligne si son serveur répond et a déjà envoyé au moins une image. */
export const checkHealth: CheckHealth = async (feed) => {
  // Un PC éteint ne répond jamais : on n'attend pas plus de 1,5 s.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS);
  try {
    const response = await fetch(`${feed.base}/health`, {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) return { online: false, fps: 0 };
    const body = (await response.json()) as { frames?: number; fps?: number };
    return { online: (body.frames ?? 0) > 0, fps: body.fps ?? 0 };
  } catch {
    return { online: false, fps: 0 };
  } finally {
    clearTimeout(timer);
  }
};
