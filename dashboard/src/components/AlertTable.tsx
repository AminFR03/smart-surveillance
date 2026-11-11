import type { Alert } from "../api/client";
import { EVENT_NAMES, formatAgo, formatTime, reasonName } from "../format";
import { ScoreBar, SeverityBadge } from "./Severity";

interface AlertTableProps {
  alerts: Alert[];
  selectedId?: string;
  /** Alertes arrivées au dernier rafraîchissement : mises en évidence. */
  freshIds?: ReadonlySet<string>;
  now?: number;
  onSelect: (alert: Alert) => void;
}

export function AlertTable({ alerts, selectedId, freshIds, now, onSelect }: AlertTableProps) {
  if (alerts.length === 0) {
    return <p className="empty">Aucune alerte pour ces filtres.</p>;
  }

  return (
    <table className="alert-table">
      <thead>
        <tr>
          <th scope="col">Gravité</th>
          <th scope="col">Événement</th>
          <th scope="col">Score</th>
          <th scope="col">Caméras</th>
          <th scope="col">Détectée</th>
        </tr>
      </thead>
      <tbody>
        {alerts.map((alert) => {
          const classes = [
            alert.event_id === selectedId ? "selected" : "",
            freshIds?.has(alert.event_id) ? "fresh" : "",
            `row-${alert.severity}`,
          ].join(" ");
          return (
            <tr
              key={alert.event_id}
              className={classes.trim()}
              aria-selected={alert.event_id === selectedId}
              tabIndex={0}
              onClick={() => onSelect(alert)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelect(alert);
                }
              }}
            >
              <td>
                <SeverityBadge severity={alert.severity} />
              </td>
              <td>
                <strong>{EVENT_NAMES[alert.event_type]}</strong>
                <span className="row-reason">{alert.reasons.map(reasonName).join(" · ")}</span>
              </td>
              <td className="row-score">
                <span>{alert.score}</span>
                <ScoreBar score={alert.score} severity={alert.severity} />
              </td>
              <td>
                {alert.cameras.map((camera) => (
                  <span key={camera} className="chip">
                    {camera}
                  </span>
                ))}
              </td>
              <td>
                <span>{formatTime(alert.detected_at)}</span>
                <span className="row-ago">{formatAgo(alert.detected_at, now)}</span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
