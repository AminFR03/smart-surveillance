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
| `surveillance/{site}/{node}/heartbeat` | edge ↔ edge | [`node-heartbeat.schema.json`](node-heartbeat.schema.json), toutes les 2 s | 1 | **oui** |
| `surveillance/{site}/{node}/pose-request` | edge → edge | [`pose-request.schema.json`](pose-request.schema.json) (offloading de la pose) | 0 | non |
| `surveillance/{site}/{camera_id}/pose-reply` | edge → edge | [`pose-reply.schema.json`](pose-reply.schema.json) | 0 | non |
| `surveillance/{site}/{hub_node}/hub-heartbeat` | hub ↔ hub | [`hub-heartbeat.schema.json`](hub-heartbeat.schema.json), toutes les 2 s | 1 | **oui** |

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

## Nœuds fog-edge : heartbeat, reprise de caméra, offloading

- Chaque nœud publie son heartbeat toutes les 2 s (retained) et écoute `surveillance/{site}/+/heartbeat`.
  Last will : le même message avec `online: false`.
- **Panne :** un nœud est perdu s'il n'a rien envoyé depuis 10 s, ou dès son last will.
  Le nœud de secours vivant le moins chargé reprend sa caméra ; égalité : le plus petit `node_id`.
  Un nœud jamais vu n'est pas « en panne ». La caméra est rendue quand son nœud revient.
- **Offloading :** si le CPU de mon nœud dépasse 80 % et qu'un nœud `pose_worker` vivant est au moins
  20 points plus bas, la caméra envoie `pose-request` à ce nœud et attend `pose-reply` 1,5 s ;
  sinon elle calcule la pose elle-même.

## Fog-hub de secours

- Chaque fog-hub publie `hub-heartbeat` toutes les 2 s (retained), avec sa `priority` (1 = principal).
- **Le hub vivant de plus petite priorité est actif** (égalité : le plus petit `hub_node`) : lui seul
  envoie les alertes et sonne la sirène. Les autres reçoivent les mêmes messages et tiennent leurs
  règles à jour, en secours.
- Un hub est perdu s'il n'a rien envoyé depuis 10 s, ou dès son last will. Le secours devient actif
  et rejoue les détections reçues depuis le dernier heartbeat de l'ancien hub actif.
- Session MQTT persistante (`clean_session = false`, `client_id` = `fog-hub-{hub_node}`) : pendant une
  courte coupure du hub, le courtier garde ses candidats QoS 1 et les lui donne au retour.

## Côté client

| Paramètre | fog-edge | fog-hub | cloud-api |
|---|---|---|---|
| `client_id` | `edge-{camera_id}` | `fog-hub-{hub_node}` | `alerts-api-{hostname}` |
| `clean_session` | `false` | `false` | `false` |
| Keepalive | 30 s | 30 s | 30 s |
| Reconnexion | automatique (1 s → 30 s) | automatique (1 s → 30 s) | automatique (1 s → 30 s) |
