import { useEffect, useState, type FormEvent } from "react";
import { EVENT_TYPES, SEVERITIES, type AlertFilters, type EventType, type Severity } from "../api/client";
import { EVENT_NAMES, SEVERITY_NAMES, localInputToUtc } from "../format";

interface FiltersProps {
  onApply: (filters: AlertFilters) => void;
  /** Gravité choisie ailleurs (clic sur un compteur) : le formulaire la reflète. */
  severity?: Severity | "";
}

const EMPTY = {
  camera_id: "",
  event_type: "" as EventType | "",
  severity: "" as Severity | "",
  zone: "",
  min_score: "",
  from: "",
  to: "",
};

export function Filters({ onApply, severity = "" }: FiltersProps) {
  const [form, setForm] = useState(EMPTY);

  useEffect(() => setForm((current) => ({ ...current, severity })), [severity]);

  const update = (field: keyof typeof EMPTY) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const minScore = Number.parseInt(form.min_score, 10);
    onApply({
      camera_id: form.camera_id.trim() || undefined,
      event_type: form.event_type || undefined,
      severity: form.severity || undefined,
      zone: form.zone.trim() || undefined,
      min_score: Number.isNaN(minScore) ? undefined : Math.min(100, Math.max(0, minScore)),
      from: localInputToUtc(form.from),
      to: localInputToUtc(form.to),
    });
  };

  const reset = () => {
    setForm(EMPTY);
    onApply({});
  };

  return (
    <form className="filters" onSubmit={submit} aria-label="Filtres">
      <label>
        Type
        <select value={form.event_type} onChange={(e) => update("event_type")(e.target.value)}>
          <option value="">Tous</option>
          {EVENT_TYPES.map((type) => (
            <option key={type} value={type}>
              {EVENT_NAMES[type]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Gravité
        <select value={form.severity} onChange={(e) => update("severity")(e.target.value)}>
          <option value="">Toutes</option>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {SEVERITY_NAMES[s]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Caméra
        <input
          value={form.camera_id}
          onChange={(e) => update("camera_id")(e.target.value)}
          placeholder="cam-01"
        />
      </label>
      <label>
        Zone
        <input value={form.zone} onChange={(e) => update("zone")(e.target.value)} placeholder="zone-b" />
      </label>
      <label>
        Score min.
        <input
          type="number"
          min={0}
          max={100}
          value={form.min_score}
          onChange={(e) => update("min_score")(e.target.value)}
          placeholder="0"
        />
      </label>
      <label>
        Du
        <input type="datetime-local" value={form.from} onChange={(e) => update("from")(e.target.value)} />
      </label>
      <label>
        Au
        <input type="datetime-local" value={form.to} onChange={(e) => update("to")(e.target.value)} />
      </label>
      <div className="filters-actions">
        <button type="submit">Filtrer</button>
        <button type="button" className="secondary" onClick={reset}>
          Réinitialiser
        </button>
      </div>
    </form>
  );
}
