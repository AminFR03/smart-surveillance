import { CameraWall } from "./components/CameraWall";
import { AlertsPage } from "./pages/AlertsPage";

interface AppProps {
  /** "cameras" : seulement les caméras de ce nœud (PC2 / PC3), sans alertes ni compteurs. */
  view?: string;
}

export function App({ view = import.meta.env.VITE_VIEW }: AppProps) {
  const camerasOnly = view === "cameras";
  return (
    <>
      <header className="app-header">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <div>
            <h1>Vidéosurveillance intelligente</h1>
            <p>
              {camerasOnly
                ? "Nœud fog-edge · caméra en direct"
                : "Parking · alertes du fog-hub"}
            </p>
          </div>
        </div>
        <ol className="pipeline" aria-label="Chemin d'une alerte">
          <li>Caméras</li>
          <li>Fog-edge</li>
          <li>Fog-hub</li>
          <li>Cloud</li>
        </ol>
      </header>
      {camerasOnly ? (
        <main className="cameras-only">
          <CameraWall />
          <p className="cameras-only-note">
            Les alertes sont décidées par le fog-hub et affichées sur le dashboard du PC1.
          </p>
        </main>
      ) : (
        <AlertsPage />
      )}
    </>
  );
}
