import { photoUrl, type Alert } from "../api/client";
import { LABEL_NAMES, formatConfidence, formatDateTime, formatDelay } from "../format";

interface AlertCardProps {
  alert: Alert;
  apiBase?: string;
}

export function AlertCard({ alert, apiBase }: AlertCardProps) {
  const label = LABEL_NAMES[alert.label];

  return (
    <article className="alert-card" aria-label="Détail de l'alerte">
      <img
        src={photoUrl(alert, apiBase)}
        alt={`${label} détecté(e) par ${alert.camera_id}`}
        loading="lazy"
      />
      <h2>
        {label} · {formatConfidence(alert.confidence)}
      </h2>
      <dl>
        <dt>Lieu</dt>
        <dd>
          {alert.site} / {alert.camera_id}
        </dd>
        <dt>Nœud fog</dt>
        <dd>{alert.fog_node}</dd>
        <dt>Détectée au fog</dt>
        <dd>{formatDateTime(alert.detected_at)}</dd>
        <dt>Reçue au cloud</dt>
        <dd>
          {formatDateTime(alert.received_at)} (+{formatDelay(alert.detected_at, alert.received_at)})
        </dd>
        <dt>Zone</dt>
        <dd>[{alert.bbox.join(", ")}]</dd>
        <dt>Identifiant</dt>
        <dd className="mono">{alert.event_id}</dd>
      </dl>
    </article>
  );
}
