# Dashboard — supervision web (React + TypeScript)

- Les **3 caméras en direct** (flux MJPEG des nœuds fog-edge), encadrées en rouge quand elles sont
  dans l'alerte sélectionnée.
- Les **alertes** du cloud : compteurs par gravité, filtres (type, gravité, caméra, zone, score,
  dates), pagination, rafraîchissement automatique.
- Le **détail d'une alerte** : images clés, score, « Pourquoi cette alerte ? », caméras, délai
  fog → cloud.
- Le mode **caméra seule** (`VITE_VIEW=cameras`) pour les PC des nœuds : la caméra, sans les alertes.

## Lancer

```powershell
cd dashboard
npm ci
npm run dev          # http://localhost:5173 ; /api est relayé vers http://localhost:8000
```

Variables : `VITE_CAMERA_FEEDS="cam-01=http://hôte:8101,cam-02=…"` (adresses des caméras ;
plusieurs adresses par caméra séparées par `|`, ex. `cam-02=http://pc2:8102|http://pc1:8102` :
si le nœud de la caméra tombe, la tuile suit le PC qui l'a reprise),
`VITE_VIEW=cameras` (mode caméra seule), `API_URL` (adresse de l'API pour le relais `/api`).

## Tests

```powershell
npx eslint src
npx vitest run
```
