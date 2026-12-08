import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchAlerts,
  fetchCounts,
  type Alert,
  type AlertFilters,
  type AlertPage,
  type LoadAlerts,
  type LoadCounts,
  type Severity,
  type SeverityCounts,
} from "../api/client";
import { CAMERA_FEEDS, type CameraFeed, type CheckHealth } from "../cameras";
import { AlertCard } from "../components/AlertCard";
import { AlertTable } from "../components/AlertTable";
import { CameraWall } from "../components/CameraWall";
import { Filters } from "../components/Filters";
import { SummaryBar } from "../components/SummaryBar";
import { EVENT_NAMES, formatTime } from "../format";

interface AlertsPageProps {
  loadAlerts?: LoadAlerts;
  loadCounts?: LoadCounts;
  pageSize?: number;
  /** Rafraîchissement automatique en ms ; 0 pour le désactiver. */
  refreshMs?: number;
  /** Durée de la mise en évidence d'une nouvelle alerte. */
  freshMs?: number;
  apiBase?: string;
  /** Caméras en direct en haut de page ; [] pour les masquer. */
  cameraFeeds?: CameraFeed[];
  checkCameraHealth?: CheckHealth;
}

export function AlertsPage({
  loadAlerts = fetchAlerts,
  loadCounts = fetchCounts,
  pageSize = 20,
  refreshMs = 3000,
  freshMs = 8000,
  apiBase,
  cameraFeeds = CAMERA_FEEDS,
  checkCameraHealth,
}: AlertsPageProps) {
  const [filters, setFilters] = useState<AlertFilters>({});
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<AlertPage | null>(null);
  const [counts, setCounts] = useState<SeverityCounts | null>(null);
  const [selected, setSelected] = useState<Alert | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [freshIds, setFreshIds] = useState<ReadonlySet<string>>(new Set());
  const [newCritical, setNewCritical] = useState<Alert | null>(null);

  // Alertes déjà vues : la première liste n'est pas « nouvelle ».
  const known = useRef<Set<string> | null>(null);
  // Tant que l'opérateur n'a rien choisi, la plus récente reste affichée.
  const userPicked = useRef(false);

  const load = useCallback(async () => {
    try {
      const [result, totals] = await Promise.all([
        loadAlerts(filters, { limit: pageSize, offset }),
        loadCounts(),
      ]);
      setPage(result);
      setCounts(totals);
      setError(null);
      setUpdatedAt(new Date().toISOString());

      const arrived = known.current
        ? result.items.filter((item) => !known.current?.has(item.event_id))
        : [];
      known.current = new Set([...(known.current ?? []), ...result.items.map((i) => i.event_id)]);
      if (arrived.length > 0) {
        setFreshIds(new Set(arrived.map((item) => item.event_id)));
        const critical = arrived.find((item) => item.severity === "critical");
        if (critical) setNewCritical(critical);
      }

      setSelected((current) => {
        const stillThere = current && result.items.find((i) => i.event_id === current.event_id);
        if (stillThere && userPicked.current) return stillThere;
        return result.items[0] ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [loadAlerts, loadCounts, filters, offset, pageSize]);

  useEffect(() => {
    void load();
    if (refreshMs <= 0) return undefined;
    const timer = setInterval(() => void load(), refreshMs);
    return () => clearInterval(timer);
  }, [load, refreshMs]);

  useEffect(() => {
    if (freshIds.size === 0) return undefined;
    const timer = setTimeout(() => setFreshIds(new Set()), freshMs);
    return () => clearTimeout(timer);
  }, [freshIds, freshMs]);

  const applyFilters = (next: AlertFilters) => {
    setLoading(true);
    setOffset(0);
    setFilters(next);
  };

  const pickSeverity = (severity: Severity | "") =>
    applyFilters({ ...filters, severity: severity || undefined });

  const detailRef = useRef<HTMLElement>(null);

  const select = (alert: Alert) => {
    userPicked.current = true;
    setSelected(alert);
    // Sur téléphone, le détail est au-dessus de la liste : on remonte pour voir la photo.
    if (window.matchMedia?.("(max-width: 1000px)").matches) {
      detailRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    }
  };

  const showCritical = (alert: Alert) => {
    userPicked.current = true;
    setSelected(alert);
    setNewCritical(null);
  };

  const total = page?.total ?? 0;
  const lastShown = Math.min(offset + pageSize, total);
  const now = updatedAt ? Date.parse(updatedAt) : undefined;

  return (
    <main className="alerts-page">
      <div className="status-line">
        {error ? (
          <span className="live offline">API injoignable</span>
        ) : (
          <span className="live">
            En direct{updatedAt ? ` · mis à jour à ${formatTime(updatedAt)}` : ""}
          </span>
        )}
      </div>

      {newCritical && (
        <div className="critical-banner" role="alert">
          <strong>Nouvelle alerte critique :</strong> {EVENT_NAMES[newCritical.event_type]} (
          {newCritical.cameras.join(", ")}, score {newCritical.score})
          <button type="button" onClick={() => showCritical(newCritical)}>
            Voir
          </button>
          <button type="button" className="secondary" onClick={() => setNewCritical(null)}>
            Fermer
          </button>
        </div>
      )}

      <CameraWall
        feeds={cameraFeeds}
        highlighted={selected?.cameras}
        {...(checkCameraHealth ? { checkHealth: checkCameraHealth } : {})}
      />

      <SummaryBar counts={counts} activeSeverity={filters.severity ?? ""} onPick={pickSeverity} />
      <Filters onApply={applyFilters} severity={filters.severity ?? ""} />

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
              freshIds={freshIds}
              now={now}
              onSelect={select}
            />
          )}
        </div>
        <aside className="alerts-detail" ref={detailRef}>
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
