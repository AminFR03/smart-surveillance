# Contrat MQTT v2 (edge → hub → cloud)

Modifié uniquement par une Pull Request approuvée par P1, P2 et P3.

## Deux courtiers

| Courtier | Où | Qui s'y connecte |
|---|---|---|
| **Local** | Mosquitto sur le fog-hub | Les fog-edge et le fog-hub. Marche sans internet. |
| **Cloud** | Mosquitto dans le cluster cloud | Le fog-hub (publie) et le cloud-api (s'abonne). |

## Topics

| Topic | Sens | Corps | QoS | Retained |
|---|---|---|---|---|
| `surveillance/{site}/{camera_id}/tracks` | edge → hub | [`track-event.schema.json`](track-event.schema.json), ~5 messages/s | 0 | non |
| `surveillance/{site}/{camera_id}/candidates` | edge → hub | [`candidate-event.schema.json`](candidate-event.schema.json) | 1 | non |
| `surveillance/{site}/{camera_id}/clip-request` | hub → edge | demande d'export du tampon vidéo | 1 | non |
| `surveillance/{site}/hub/alerts` | hub → cloud | [`alert-event.schema.json`](alert-event.schema.json) | 1 | non |
| `surveillance/{site}/{node}/status` | chaque nœud | `online` / `offline` (texte brut) | 1 | **oui** |

Les segments `{site}`, `{camera_id}` et `{node}` respectent `^[a-z0-9][a-z0-9-]{0,62}$`
(minuscules, chiffres, tirets). `{site}` est identique au champ `site` du message.

## Alertes (hub → cloud)

- Publiées par `fog-hub` (P1), consommées par `cloud-api` (P1).
- Corps : JSON UTF-8 conforme à [`alert-event.schema.json`](alert-event.schema.json) (`schema_version` 2).
  Exemple : [`examples/alert-event.valid.json`](examples/alert-event.valid.json).
- L'abonné cloud écoute avec un abonnement partagé `$share/alerts-api/surveillance/+/hub/alerts`
  pour pouvoir lancer plusieurs réplicas de l'API.
- QoS 1 peut livrer deux fois le même message, et l'outbox du hub rejoue les alertes en attente :
  **le cloud ignore tout `event_id` déjà reçu** (compté dans `alerts_duplicate_total`).
- **Une alerte envoyée n'est jamais modifiée.** Si la même piste devient plus grave
  (`suspect` → `critical`), le hub publie une **nouvelle** alerte avec un **nouvel** `event_id`.
- Anti-spam côté hub : au plus une alerte par groupe de pistes, par `event_type` et par gravité,
  pendant le cooldown.
- Un message invalide (JSON cassé, schéma non respecté, topic qui ne correspond pas au corps)
  est journalisé puis ignoré : il ne bloque jamais l'abonné.

## Statut des nœuds

- Publié par chaque nœud (edges et hub) au démarrage : `online` (texte brut, retained, QoS 1).
- Last will configuré à la connexion : `offline` (retained, QoS 1), envoyé par le courtier
  si le nœud disparaît sans se déconnecter proprement.

## Côté client

| Paramètre | fog-edge | fog-hub | cloud-api |
|---|---|---|---|
| `client_id` | `edge-{camera_id}` | `hub-{hub_node}` | `alerts-api-{hostname}` |
| `clean_session` | `false` | `false` | `false` |
| Keepalive | 30 s | 30 s | 30 s |
| Reconnexion | automatique (1 s → 30 s) | automatique (1 s → 30 s) | automatique (1 s → 30 s) |
