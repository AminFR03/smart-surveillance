import { useEffect, useState } from "react";
import { keyframeUrl, type Alert } from "../api/client";
import {
  EVENT_NAMES,
  SEVERITY_ACTIONS,
  formatDateTime,
  formatDelay,
  isBonusReason,
  reasonName,
  wasReplayed,
} from "../format";
import { ScoreBar, SeverityBadge } from "./Severity";

interface AlertCardProps {
  alert: Alert;
  apiBase?: string;
}

export function AlertCard({ alert, apiBase }: AlertCardProps) {
  const [frame, setFrame] = useState(0);
  useEffect(() => setFrame(0), [alert.event_id]);

  const title = EVENT_NAMES[alert.event_type];
  const replayed = wasReplayed(alert.detected_at, alert.received_at);

  return (
    <article className={`alert-card card-${alert.severity}`} aria-label="Détail de l'alerte">
      <div className="keyframe">
        <img
          src={keyframeUrl(alert, frame, apiBase)}
          alt={`${title} vue par ${alert.cameras.join(", ")}, image ${frame + 1}`}
          loading="lazy"
        />
        {alert.keyframe_urls.length > 1 && (
          <div className="keyframe-picker" role="group" aria-label="Images clés">
            {alert.keyframe_urls.map((_, index) => (
              <button
                key={index}
                type="button"
                className={index === frame ? "active" : undefined}
                aria-pressed={index === frame}
                onClick={() => setFrame(index)}
              >
                {index + 1}
              </button>
            ))}
          </div>
        )}
      </div>

      <header className="card-header">
        <SeverityBadge severity={alert.severity} />
        <h2>{title}</h2>
        <span className="card-score">{alert.score}/100</span>
      </header>
      <ScoreBar score={alert.score} severity={alert.severity} />
      <p className="card-action">{SEVERITY_ACTIONS[alert.severity]}</p>

      <h3>Pourquoi cette alerte ?</h3>
      <ul className="reasons">
        {alert.reasons.map((code) => (
          <li key={code} className={isBonusReason(code) ? "bonus" : undefined}>
            {reasonName(code)}
            {isBonusReason(code) && <span className="bonus-tag">bonus</span>}
          </li>
        ))}
      </ul>

      <dl>
        <dt>Caméras</dt>
        <dd>
          {alert.cameras.map((camera) => (
            <span key={camera} className="chip">
              {camera}
            </span>
          ))}
        </dd>
        <dt>Lieu</dt>
        <dd>
          {alert.site}
          {alert.zone ? ` / ${alert.zone}` : ""}
        </dd>
        <dt>Pistes suivies</dt>
        <dd>{alert.track_ids.length > 0 ? alert.track_ids.map((id) => `#${id}`).join(", ") : "—"}</dd>
        <dt>Détectée au fog</dt>
        <dd>{formatDateTime(alert.detected_at)}</dd>
        <dt>Reçue au cloud</dt>
        <dd>
          {formatDateTime(alert.received_at)} (+{formatDelay(alert.detected_at, alert.received_at)})
          {replayed && <span className="replayed">rejouée après une coupure réseau</span>}
        </dd>
        <dt>Clip vidéo</dt>
        <dd>{alert.clip_available ? "Disponible" : "Pas encore"}</dd>
        <dt>Nœud fog-hub</dt>
        <dd>{alert.hub_node}</dd>
        <dt>Identifiant</dt>
        <dd className="mono">{alert.event_id}</dd>
      </dl>
      <p className="disclaimer">Comportement suspect détecté automatiquement : un humain valide l'alerte.</p>
    </article>
  );
}
