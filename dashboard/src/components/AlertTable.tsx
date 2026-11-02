import type { Alert } from "../api/client";
import { LABEL_NAMES, formatConfidence, formatDateTime } from "../format";

interface AlertTableProps {
  alerts: Alert[];
  selectedId?: string;
  onSelect: (alert: Alert) => void;
}

export function AlertTable({ alerts, selectedId, onSelect }: AlertTableProps) {
  if (alerts.length === 0) {
    return <p className="empty">Aucune alerte pour ces filtres.</p>;
  }

  return (
    <table className="alert-table">
      <thead>
        <tr>
          <th scope="col">Détectée le</th>
          <th scope="col">Site</th>
          <th scope="col">Caméra</th>
          <th scope="col">Type</th>
          <th scope="col">Confiance</th>
        </tr>
      </thead>
      <tbody>
        {alerts.map((alert) => (
          <tr
            key={alert.event_id}
            className={alert.event_id === selectedId ? "selected" : undefined}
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
            <td>{formatDateTime(alert.detected_at)}</td>
            <td>{alert.site}</td>
            <td>{alert.camera_id}</td>
            <td>
              <span className={`badge badge-${alert.label}`}>{LABEL_NAMES[alert.label]}</span>
            </td>
            <td>{formatConfidence(alert.confidence)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
