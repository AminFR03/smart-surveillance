import { AlertsPage } from "./pages/AlertsPage";

export function App() {
  return (
    <>
      <header className="app-header">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <div>
            <h1>Vidéosurveillance intelligente</h1>
            <p>Parking · alertes du fog-hub</p>
          </div>
        </div>
        <ol className="pipeline" aria-label="Chemin d'une alerte">
          <li>Caméras</li>
          <li>Fog-edge</li>
          <li>Fog-hub</li>
          <li>Cloud</li>
        </ol>
      </header>
      <AlertsPage />
    </>
  );
}
