import type { Severity } from "../api/client";
import { CRITICAL_FROM, SEVERITY_NAMES, SUSPECT_FROM } from "../format";

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`severity severity-${severity}`}>{SEVERITY_NAMES[severity]}</span>;
}

/** Score sur 100, avec les seuils suspect (30) et critique (60) dessinés. */
export function ScoreBar({ score, severity }: { score: number; severity: Severity }) {
  return (
    <div
      className="score-bar"
      role="meter"
      aria-label="Score de gravité"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={score}
    >
      <div className={`score-fill severity-bg-${severity}`} style={{ width: `${score}%` }} />
      <span className="score-mark" style={{ left: `${SUSPECT_FROM}%` }} />
      <span className="score-mark" style={{ left: `${CRITICAL_FROM}%` }} />
    </div>
  );
}
