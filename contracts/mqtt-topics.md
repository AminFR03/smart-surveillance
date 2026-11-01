# Contrat MQTT (fog → cloud)

Modifié uniquement par une Pull Request approuvée par P1, P2 et P3.

| Élément | Valeur |
|---|---|
| Courtier | Mosquitto dans le cluster cloud ; les nœuds fog s'y connectent et se reconnectent seuls |
| Topic des alertes | `surveillance/{site}/{camera_id}/alerts` |
| Topic de statut | `surveillance/{site}/{fog_node}/status` |
| QoS | 1 (au moins une fois) pour les deux topics |
| Retained | alertes : **non** ; statut : **oui** |

Les segments `{site}`, `{camera_id}` et `{fog_node}` respectent `^[a-z0-9][a-z0-9-]{0,62}$`
(minuscules, chiffres, tirets) et sont identiques aux champs du même nom dans le message.

## Alertes

- Publiées par `fog-detector` (P2), consommées par `cloud-api` (P1).
- Corps : JSON UTF-8 conforme à [`alert-event.schema.json`](alert-event.schema.json).
  Exemple : [`examples/alert-event.valid.json`](examples/alert-event.valid.json).
- L'abonné cloud écoute `surveillance/+/+/alerts` avec un abonnement partagé
  `$share/alerts-api/surveillance/+/+/alerts` pour pouvoir lancer plusieurs réplicas de l'API.
- QoS 1 peut livrer deux fois le même message, et l'outbox du fog rejoue les alertes en attente :
  **le cloud ignore tout `event_id` déjà reçu** (compté dans `alerts_duplicate_total`).
- Un message invalide (JSON cassé, schéma non respecté, topic qui ne correspond pas au corps)
  est journalisé puis ignoré : il ne bloque jamais l'abonné.

## Statut des nœuds fog

- Publié par chaque nœud fog au démarrage : `online` (texte brut, retained, QoS 1).
- Last will configuré à la connexion : `offline` (retained, QoS 1), envoyé par le courtier
  si le nœud disparaît sans se déconnecter proprement.

## Côté client

| Paramètre | Fog (publisher) | Cloud (subscriber) |
|---|---|---|
| `client_id` | `fog-{fog_node}` | `alerts-api-{hostname}` |
| `clean_session` | `false` | `false` |
| Keepalive | 30 s | 30 s |
| Reconnexion | automatique (1 s → 30 s) | automatique (1 s → 30 s) |
