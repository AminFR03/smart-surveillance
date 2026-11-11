import { SEVERITIES, type Severity, type SeverityCounts } from "../api/client";
import { SEVERITY_NAMES } from "../format";

interface SummaryBarProps {
  counts: SeverityCounts | null;
  activeSeverity?: Severity | "";
  onPick: (severity: Severity | "") => void;
}

/** Compteurs par gravité ; un clic filtre la liste sur cette gravité. */
export function SummaryBar({ counts, activeSeverity = "", onPick }: SummaryBarProps) {
  const total = counts ? SEVERITIES.reduce((sum, s) => sum + counts[s], 0) : null;

  return (
    <section className="summary" aria-label="Résumé des alertes">
      <button
        type="button"
        className={`kpi kpi-total${activeSeverity === "" ? " active" : ""}`}
        onClick={() => onPick("")}
      >
        <span className="kpi-value">{total ?? "–"}</span>
        <span className="kpi-label">Toutes les alertes</span>
      </button>
      {SEVERITIES.map((severity) => (
        <button
          key={severity}
          type="button"
          className={`kpi kpi-${severity}${activeSeverity === severity ? " active" : ""}`}
          aria-pressed={activeSeverity === severity}
          onClick={() => onPick(activeSeverity === severity ? "" : severity)}
        >
          <span className="kpi-value">{counts ? counts[severity] : "–"}</span>
          <span className="kpi-label">{SEVERITY_NAMES[severity]}s</span>
        </button>
      ))}
    </section>
  );
}
