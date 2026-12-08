// Caméras affichées en direct : flux MJPEG servis par les nœuds fog-edge.

export interface CameraFeed {
  id: string;
  /** Adresse du serveur de la caméra, sans « / » final : http://localhost:8101 */
  base: string;
}

export interface CameraHealth {
  online: boolean;
  fps: number;
}

export type CheckHealth = (feed: CameraFeed) => Promise<CameraHealth>;

export const DEFAULT_FEEDS: CameraFeed[] = [
  { id: "cam-01", base: "http://localhost:8101" },
  { id: "cam-02", base: "http://localhost:8102" },
  { id: "cam-03", base: "http://localhost:8103" },
];

/** VITE_CAMERA_FEEDS="cam-01=http://192.168.1.20:8101,cam-02=..." ; vide = DEFAULT_FEEDS. */
export function parseFeeds(value: string | undefined): CameraFeed[] {
  if (!value || !value.trim()) return DEFAULT_FEEDS;
  return value
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean)
    .map((entry) => {
      const [id, base] = entry.split("=", 2).map((part) => part.trim());
      return { id, base: (base ?? "").replace(/\/+$/, "") };
    })
    .filter((feed) => feed.id && feed.base);
}

export const CAMERA_FEEDS: CameraFeed[] = parseFeeds(import.meta.env.VITE_CAMERA_FEEDS);

export function streamUrl(feed: CameraFeed): string {
  return `${feed.base}/stream.mjpg`;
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
  try {
    const response = await fetch(`${feed.base}/health`, { cache: "no-store" });
    if (!response.ok) return { online: false, fps: 0 };
    const body = (await response.json()) as { frames?: number; fps?: number };
    return { online: (body.frames ?? 0) > 0, fps: body.fps ?? 0 };
  } catch {
    return { online: false, fps: 0 };
  }
};
