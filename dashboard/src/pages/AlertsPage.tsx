import { useCallback, useEffect, useState } from "react";
import { fetchAlerts, type Alert, type AlertFilters, type AlertPage, type LoadAlerts } from "../api/client";
import { AlertCard } from "../components/AlertCard";
import { AlertTable } from "../components/AlertTable";
import { Filters } from "../components/Filters";

interface AlertsPageProps {
  loadAlerts?: LoadAlerts;
  pageSize?: number;
  /** Rafraîchissement automatique en ms ; 0 pour le désactiver. */
  refreshMs?: number;
  apiBase?: string;
}

export function AlertsPage({
  loadAlerts = fetchAlerts,
  pageSize = 20,
  refreshMs = 5000,
  apiBase,
}: AlertsPageProps) {
  const [filters, setFilters] = useState<AlertFilters>({});
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<AlertPage | null>(null);
  const [selected, setSelected] = useState<Alert | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const result = await loadAlerts(filters, { limit: pageSize, offset });
      setPage(result);
      setError(null);
      setSelected((current) => {
        if (current && result.items.some((item) => item.event_id === current.event_id)) {
          return current;
        }
        return result.items[0] ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [loadAlerts, filters, offset, pageSize]);

  useEffect(() => {
    void load();
    if (refreshMs <= 0) return undefined;
    const timer = setInterval(() => void load(), refreshMs);
    return () => clearInterval(timer);
  }, [load, refreshMs]);

  const applyFilters = (next: AlertFilters) => {
    setLoading(true);
    setOffset(0);
    setFilters(next);
  };

  const total = page?.total ?? 0;
  const lastShown = Math.min(offset + pageSize, total);

  return (
    <main className="alerts-page">
      <Filters onApply={applyFilters} />

      {error && (
        <p role="alert" className="error">
          Impossible de charger les alertes : {error}
        </p>
      )}

      <section className="alerts-layout">
        <div className="alerts-list">
          <div className="list-header">
            <span aria-live="polite">
              {loading ? "Chargement…" : `${total} alerte${total > 1 ? "s" : ""}`}
            </span>
            <div className="pager">
              <button
                type="button"
                onClick={() => setOffset(Math.max(0, offset - pageSize))}
                disabled={offset === 0}
              >
                ← Précédent
              </button>
              <span>{total > 0 ? `${offset + 1}–${lastShown}` : "0"}</span>
              <button
                type="button"
                onClick={() => setOffset(offset + pageSize)}
                disabled={lastShown >= total}
              >
                Suivant →
              </button>
            </div>
          </div>
          {page && (
            <AlertTable
              alerts={page.items}
              selectedId={selected?.event_id}
              onSelect={setSelected}
            />
          )}
        </div>
        <aside className="alerts-detail">
          {selected ? (
            <AlertCard alert={selected} apiBase={apiBase} />
          ) : (
            <p className="empty">Sélectionnez une alerte.</p>
          )}
        </aside>
      </section>
    </main>
  );
}
