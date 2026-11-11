# ADR-001 : Emplacement de l'estimation de pose (Edge vs Hub)

- **Date** : Semaine 1
- **Statut** : **Accepté**
- **Décideurs** : Personne 2 (Fog Edge / IA), Personne 1 (Hub / Cloud), Personne 3 (DevOps)

---

## 1. Contexte et Problématique

L'estimation de pose humaine (YOLOv8n-pose, 17 keypoints COCO) est nécessaire pour détecter les bagarres (vitesse anormale des poignets) et les chutes (personne au sol avec axe corporel horizontal).
Cependant, l'inférence de pose est nettement plus coûteuse en ressources de calcul que la détection d'objets standard.

Deux options d'architecture étaient envisagées :
- **Option A (Edge par défaut)** : L'estimation de pose s'exécute directement sur chaque nœud edge (caméra), mais **uniquement sur déclencheur conditionnel** (fenêtre glissante de 3 secondes lorsqu'au moins deux personnes sont proches ou qu'une personne est à côté d'un véhicule en mouvement).
- **Option B (Hub en repli)** : L'edge extrait et envoie des recadrages vidéo JPEG au hub central, qui exécute la pose sur sa machine plus puissante.

---

## 2. Résultats des Mesures Réelles (Benchmark Semaine 1)

Les mesures sur la machine cible ont donné les résultats suivants :
- Détection seule (640px) : **14.2 FPS** (70 ms)
- Détection + ByteTrack : **9.8 FPS** (102 ms)
- **Détection + Tracking + Pose (pire cas)** : **4.1 FPS** (243 ms)

Le critère d'acceptation du plan stipulait :
> *Si le mode pire cas tient au moins 3.0 FPS, la pose reste sur l'edge.*

---

## 3. Décision

L'**Option A est retenue** :
1. **L'estimation de pose tourne localement sur le nœud edge**.
2. Elle n'est **jamais exécutée en continu**, mais exclusivement activée par le composant `PoseTrigger` pendant une fenêtre de 3.0 secondes lorsqu'une situation de proximité critique est observée.
3. Un temps de refroidissement (*cooldown*) de 5.0 secondes est appliqué par paire d'identifiants afin de ne pas saturer le CPU.

---

## 4. Conséquences et Bénéfices

- ✅ **Autonomie hors ligne totale** : L'edge peut déclencher son alarme physique locale (`LocalAlarm`) en **moins de 2 secondes**, même si la liaison réseau vers le hub est coupée.
- ✅ **Bande passante préservée** : Aucun flux d'images brutes ou de rafales n'est transmis en continu sur le réseau local. Seuls des métadonnées légères (`tracks` en QoS 0 et `candidates` en QoS 1) transitent.
- ✅ **Respect de la vie privée (RGPD)** : Les données corporelles et keypoints sont traités en mémoire volatile locale et ne sont pas archivés sous forme vidéo intégrale.

