import { AlertsPage } from "./pages/AlertsPage";

export function App() {
  return (
    <>
      <header className="app-header">
        <h1>Vidéosurveillance intelligente</h1>
        <p>Alertes détectées par les nœuds fog</p>
      </header>
      <AlertsPage />
    </>
  );
}
