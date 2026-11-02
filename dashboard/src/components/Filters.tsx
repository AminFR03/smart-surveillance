import { useState, type FormEvent } from "react";
import { LABELS, type AlertFilters, type Label } from "../api/client";
import { LABEL_NAMES, localInputToUtc } from "../format";

interface FiltersProps {
  onApply: (filters: AlertFilters) => void;
}

const EMPTY = { site: "", camera_id: "", label: "" as Label | "", from: "", to: "" };

export function Filters({ onApply }: FiltersProps) {
  const [form, setForm] = useState(EMPTY);

  const update = (field: keyof typeof EMPTY) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onApply({
      site: form.site.trim() || undefined,
      camera_id: form.camera_id.trim() || undefined,
      label: form.label || undefined,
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
        Site
        <input
          value={form.site}
          onChange={(e) => update("site")(e.target.value)}
          placeholder="parking-nord"
        />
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
        Type
        <select value={form.label} onChange={(e) => update("label")(e.target.value)}>
          <option value="">Tous</option>
          {LABELS.map((label) => (
            <option key={label} value={label}>
              {LABEL_NAMES[label]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Du
        <input
          type="datetime-local"
          value={form.from}
          onChange={(e) => update("from")(e.target.value)}
        />
      </label>
      <label>
        Au
        <input
          type="datetime-local"
          value={form.to}
          onChange={(e) => update("to")(e.target.value)}
        />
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
