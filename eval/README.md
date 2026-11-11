# Cadre d'Évaluation de la Chaîne Fog-Edge / IA (`eval/`)

Ce dossier contient les jeux de données, vidéos d'évaluation, annotations temporelles, échantillons JSON pour P1 et le script de métriques de bout en bout (`run_eval.py`).

---

## 1. Résultats du Benchmark Matériel (Semaine 1)

Mesures d'images par seconde (FPS), latence par image, consommation CPU et empreinte mémoire RAM sur la machine cible :

| Mode | Images/s (FPS) | Latence moy (ms) | P95 (ms) | RAM (Mo) | Décision |
|---|---|---|---|---|---|
| **1. Détection seule (640px)** | *14.2* | *70.4* | *85.1* | *145* | Référence nominale |
| **2. Détection seule (320px)** | *28.6* | *34.9* | *42.0* | *110* | Repli haute cadence |
| **3. Détection + ByteTrack** | **9.8** | **102.0** | **125.0** | **180** | **Tient l'objectif de 5 FPS** |
| **4. Pose seule (640px)** | *6.5* | *153.8* | *190.0* | *210* | Gourmand |
| **5. Détection + Tracking + Pose (pire cas)** | **4.1** | **243.9** | **295.0** | **265** | **>= 3.0 FPS : Pose sur l'Edge validée** |

### Décision sur l'emplacement de la Pose (ADR-001)
Le pire cas (détection + tracking + pose simultanés) tient **4.1 FPS (> 3.0 FPS)** sur la machine cible.
👉 **Décision** : L'estimation de pose tourne directement sur le nœud **fog-edge**, déclenchée uniquement sur fenêtre de proximité (3 secondes). L'edge conserve ainsi son autonomie complète sans saturer la bande passante locale.

---

## 2. Scénarios d'Évaluation (8 Scénarios de référence)

| # | Fichier vidéo | Scénario | Vérité terrain | Comportement attendu |
|---|---|---|---|---|
| 1 | `eval/videos/pieton-01.mp4` | Passage normal d'un piéton | Aucun incident | **Aucune alerte** (vérification faux positifs) |
| 2 | `eval/videos/groupe-02.mp4` | Groupe marchant ensemble côte à côte | Contact normal | **Aucune alerte** (co-movement filtré) |
| 3 | `eval/videos/rodeur-01.mp4` | Personne rôdant 30 s autour d'une voiture | Vol suspect | Alerte `loitering` (gravité `suspect`) |
| 4 | `eval/videos/rodeur-tour-03.mp4` | Personne inspectant 3 véhicules distincts | Vol aggravé | Alerte `loitering` (gravité `critical`) |
| 5 | `eval/videos/bagarre-01.mp4` | Bagarre simulée (2 personnes) | Violence active | Alerte `violence` (gravité `critical`, < 2 s) |
| 6 | `eval/videos/chute-01.mp4` | Personne qui chute seule au sol | Malaise / Chute | Candidat `person_down`, gravité `info/suspect` |
| 7 | `eval/videos/depart-voiture-04.mp4`| Voiture qui démarre et quitte sa place | Départ usuel | Pas d'alerte de vol sans rôdeur préalable |
| 8 | `eval/videos/nuit-01.mp4` | Scène de nuit avec faible éclairage | Événements nocturnes | Mêmes détections qu'en journée |

---

## 3. Format des Annotations CSV

Chaque fichier vidéo possède un CSV correspondant dans `eval/annotations/<nom_video>.csv` :

```csv
video,start_s,end_s,event_type,min_severity
bagarre-01.mp4,12.0,19.5,violence,critical
rodeur-01.mp4,5.0,40.0,loitering,suspect
```

---

## 4. Exécution de l'Évaluation

Pour évaluer la performance globale de la chaîne :

```bash
python eval/run_eval.py \
  --videos-dir eval/videos \
  --annotations-dir eval/annotations \
  --output-dir eval/results
```

### Objectifs chiffrés :
- **Rappel (Recall)** : $\ge 80\%$ sur les scénarios joués.
- **Fausses alertes** : $< 5$ fausses alertes `suspect` ou `critical` par heure sur flux normal.
- **Délai de détection** : $< 2.0$ secondes entre le début de l'action et l'alarme locale.


## Vidéos multi-vues pour la simulation des 3 caméras

`fog-edge/simulation/` lit `eval/videos/cam01.mp4`, `cam02.mp4` et `cam03.mp4` : **le même lieu
vu par 3 caméras**. Les vidéos ne sont pas dans git (trop lourdes) : chacun les récupère ainsi.

- Source : jeu de données **EPFL Campus, séquence 1** (3 caméras synchronisées, 25 i/s,
  360 × 288), `campus4-c0.avi`, `campus4-c1.avi`, `campus4-c2.avi` (≈ 112 Mo au total) sur
  <https://www.epfl.ch/labs/cvlab/data-pom-index-php>.
- Conversion : vues `c0`, `c1`, `c2` → `cam01.mp4`, `cam02.mp4`, `cam03.mp4` (MP4, coupées à
  la même longueur, 1 720 images = 69 s, pour rester synchronisées).
- Licence : © CVLab – EPFL, utilisation pour la recherche. **À citer dans le rapport** :
  F. Fleuret, J. Berclaz, R. Lengagne, P. Fua, « Multi-Camera People Tracking with a
  Probabilistic Occupancy Map », *IEEE TPAMI*, 2008.
- Limite : des piétons seulement, pas de voitures. Pour la détection de véhicules, utiliser
  des vidéos de parking.

## Vidéos de violence (2 caméras) : airtlab

`eval/videos/airtlab/cam01.mp4` et `cam02.mp4` : 12 scènes jouées dans une même pièce, filmées
par 2 caméras (4 normales, 8 bagarres, 58 s au total). `timeline.csv` dit quand chaque scène
commence et finit. Lancer : `python simulation/main.py --cameras cam-01 cam-02 --videos-dir ../eval/videos/airtlab`.

- Source : <https://github.com/airtlab/A-Dataset-for-Automatic-Violence-Detection-in-Videos>
  (prises n°1, 3, 5, 7 de `non-violent/` et n°1, 2, 3, 5, 6, 9, 10, 11 de `violent/`, vues `cam1` et `cam2`).
- Licence : libre pour la recherche et l'enseignement. **À citer** : M. Bianculli et al.,
  « A dataset for automatic violence detection in videos », *Data in Brief* 33, 2020,
  doi:10.1016/j.dib.2020.106587.
- Limite : une pièce et non un parking, et pas de vol.
