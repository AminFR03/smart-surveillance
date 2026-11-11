# Script de Démonstration (Semaine 10)

Ce script détaille les 5 scènes de la démonstration finale.

---

## Préparation
1. Démarrer la pile complète :
   ```bash
   cp .env.example .env
   make up
   ```
2. Vérifier les targets Prometheus et l'état des pods ArgoCD.

---

## Scène 1 : Détection et Transmission Temps Réel
- **Action** : Une personne passe devant la caméra ou une vidéo d'exemple est lue par le fog.
- **Vérification** :
  - Détection locale en < 1 seconde.
  - Alerte reçue par Mosquitto et ingérée par `cloud-api`.
  - Photo stockée dans MinIO et alerte affichée en direct sur le dashboard React.

---

## Scène 2 : Coupure Réseau & Résilience Fog (Outbox)
- **Action** : Couper la connexion réseau entre le fog et Mosquitto :
  ```bash
  docker compose stop mosquitto
  ```
- **Vérification** :
  - L'alarme locale fonctionne toujours.
  - Le fog stocke les événements dans son SQLite outbox.
  - La métrique `outbox_size` augmente.

---

## Scène 3 : Reconnexion et Rejeu (Dédoublonnage)
- **Action** : Rétablir le réseau :
  ```bash
  docker compose start mosquitto
  ```
- **Vérification** :
  - Les alertes en attente sont rejouées avec leur `detected_at` d'origine.
  - L'API ignore les éventuels doublons (`event_id` unique).
  - Aucune perte d'alerte, `outbox_size` redescend à 0.

---

## Scène 4 : GitOps Déploiement Continu
- **Action** : Modifier un libellé ou une couleur dans `dashboard/` et pusher sur `main`.
- **Vérification** :
  - CI GitHub Actions exécute `release-images.yml`.
  - Nouvelle image publiée sur GHCR avec son SHA.
  - Tag mis à jour dans `deploy/environments/prod/values-dashboard.yaml`.
  - ArgoCD synchronise automatiquement et déploie le nouveau pod.

---

## Scène 5 : Supervision & Monitoring (Grafana)
- **Action** : Ouvrir le tableau de bord Grafana `Smart Surveillance`.
- **Vérification** :
  - État des nœuds (Ready).
  - Taux d'alertes par minute.
  - Images par seconde du fog.
  - Taille de l'outbox.
  - Taux d'erreurs HTTP 5xx.
