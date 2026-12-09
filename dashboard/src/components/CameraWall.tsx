import { useEffect, useState } from "react";
import {
  CAMERA_FEEDS,
  checkHealth as defaultCheckHealth,
  hostOf,
  isLocalOnly,
  locateFeed,
  streamUrl,
  type CameraFeed,
  type CameraHealth,
  type CheckHealth,
} from "../cameras";

interface CameraWallProps {
  feeds?: CameraFeed[];
  /** Caméras de l'alerte sélectionnée : encadrées en rouge. */
  highlighted?: string[];
  checkHealth?: CheckHealth;
  /** Vérification de l'état des caméras, en ms. */
  pollMs?: number;
}

export function CameraWall({
  feeds = CAMERA_FEEDS,
  highlighted = [],
  checkHealth = defaultCheckHealth,
  pollMs = 3000,
}: CameraWallProps) {
  const [health, setHealth] = useState<Record<string, CameraHealth>>({});

  useEffect(() => {
    let active = true;
    const poll = async () => {
      const results = await Promise.all(feeds.map((feed) => locateFeed(feed, checkHealth)));
      if (active) {
        setHealth(Object.fromEntries(feeds.map((feed, i) => [feed.id, results[i]])));
      }
    };
    void poll();
    const timer = pollMs > 0 ? setInterval(() => void poll(), pollMs) : undefined;
    return () => {
      active = false;
      if (timer) clearInterval(timer);
    };
  }, [feeds, checkHealth, pollMs]);

  if (feeds.length === 0) return null;

  return (
    <section className="camera-wall" aria-label="Caméras en direct">
      {feeds.map((feed) => (
        <CameraTile
          key={feed.id}
          feed={feed}
          health={health[feed.id]}
          highlighted={highlighted.includes(feed.id)}
        />
      ))}
    </section>
  );
}

interface CameraTileProps {
  feed: CameraFeed;
  health?: CameraHealth;
  highlighted: boolean;
}

function CameraTile({ feed, health, highlighted }: CameraTileProps) {
  const online = health?.online ?? false;
  const status = health === undefined ? "Connexion…" : online ? "En direct" : "Hors ligne";
  const servedBy = online ? health?.servedBy : undefined;

  return (
    <figure
      className={`camera-tile${highlighted ? " highlighted" : ""}${online ? "" : " offline"}`}
      aria-label={`Caméra ${feed.id}`}
    >
      <figcaption>
        <span className="camera-name">{feed.id}</span>
        {highlighted && <span className="camera-alert">dans l'alerte</span>}
        {servedBy && <span className="camera-moved">reprise par {hostOf(servedBy)}</span>}
        <span className={`camera-status${online ? " on" : ""}`}>
          {status}
          {online && health && health.fps > 0 ? ` · ${health.fps.toFixed(1)} i/s` : ""}
        </span>
      </figcaption>
      <div className="camera-view">
        {online ? (
          <img src={streamUrl(feed, servedBy)} alt={`Vidéo en direct de ${feed.id}`} />
        ) : (
          <p className="camera-offline">
            {health === undefined
              ? "Connexion à la caméra…"
              : isLocalOnly(feed)
                ? "Vidéo en direct visible seulement sur le réseau du parking (fog). Le cloud reçoit les alertes et leurs photos."
                : "Caméra hors ligne — lancer fog-edge\\simulation\\main.py"}
          </p>
        )}
      </div>
    </figure>
  );
}
