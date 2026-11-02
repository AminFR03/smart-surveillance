# 0003 – Ingestion idempotente par event_id

- **Statut :** accepté
- **Date :** 2026-11-01

## Contexte

MQTT QoS 1 garantit « au moins une fois » : un message peut arriver deux fois. L'outbox du fog
rejoue les alertes en attente au retour du réseau, parfois après les avoir déjà envoyées.

## Décision

Le fog génère un `event_id` (UUID) par alerte. Le cloud l'utilise comme clé primaire :
`IngestAlert` ignore un `event_id` déjà connu, et l'insertion utilise
`ON CONFLICT (event_id) DO NOTHING` pour le cas de deux réplicas qui reçoivent le même message.

## Conséquences

- Le rejeu de l'outbox est sans risque : aucun doublon dans le dashboard (scène de démo 3).
- `alerts_duplicate_total` mesure combien de doublons ont été absorbés.
- La première version reçue gagne : un rejeu ne peut pas modifier une alerte existante.
