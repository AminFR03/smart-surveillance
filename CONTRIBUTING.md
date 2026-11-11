# Contribuer à smart-surveillance

Branches courtes, petites Pull Requests, un cercle de relecteurs et une branche `main`
toujours prête pour la démo.

## Qui possède quoi

| Dossier | Responsable | Relu par |
|---|---|---|
| `cloud-api/`, `dashboard/`, `fog-hub/`, `CONTRIBUTING.md`, `.pre-commit-config.yaml`, `sonar-project.properties` | P1 (Dev / Craftsmanship) | P3 |
| `fog-edge/`, `eval/` | P2 (Fog / IA) | P1 |
| `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile`, `README.md` | P3 (Cloud / DevOps) | P2 |
| `contracts/` | partagé | **P1 + P2 + P3** |
| `docs/` | partagé | le relecteur habituel de l'auteur |

## Mise en place (une fois)

```bash
pip install pre-commit
pre-commit install
```

Les hooks lancent `ruff`, `black`, `mypy` et `detect-secrets` à chaque commit.
Ne les contournez pas (`--no-verify` est interdit) : corrigez la cause.

## Tableau de projet

- Une Issue par tâche, avec un label `cloud`, `fog`, `devops` ou `quality` et un jalon `S1` … `S10`.
- Colonnes : Backlog → Prêt → En cours → En relecture → Terminé.
- Bloqué plus d'un jour : on le dit tout de suite dans le chat.
- Toute décision qui concerne plusieurs personnes devient un ADR court dans `docs/adr/`
  (contexte, décision, conséquences).

## Branches

- On part toujours de `main` à jour : `git switch main && git pull`.
- Nom : `feat/<zone>-<sujet>`, `fix/<zone>-<sujet>` ou `chore/<zone>-<sujet>`
  (zones : `cloud`, `dashboard`, `fog`, `deploy`, `contracts`, `docs`).
  Exemples : `feat/cloud-minio-storage`, `fix/fog-outbox-order`.
- Une branche vit **2 jours au maximum** ; au-delà, on découpe l'Issue.
- **Aucun push direct sur `main`**, pour personne (protection de branche activée).

## Commits

Format [Conventional Commits](https://www.conventionalcommits.org/fr/) :

```
<type>(<zone>): <résumé à l'impératif, en minuscules>
```

Types : `test`, `feat`, `fix`, `refactor`, `docs`, `chore`, `ci`, `build`.

Le TDD doit se voir dans l'historique : pour chaque comportement, un commit `test:`
(le test échoue) **avant** le commit `feat:` (le code minimal qui le fait passer), puis
éventuellement `refactor:`.

```
test(cloud): reject alert with unknown label
feat(cloud): validate alert label against allowed types
refactor(cloud): extract label set into domain constant
```

## Pull Requests

1. Une PR = une Issue, **moins de 400 lignes modifiées**.
2. Remplissez le modèle : Issue liée, quoi et pourquoi, comment c'est testé, captures ou logs,
   check-list « terminé ».
3. Cercle de relecture : **P1 relit P2, P2 relit P3, P3 relit P1**.
   Un changement dans `contracts/` demande les trois approbations.
4. Le relecteur répond **sous 24 h**.
5. Le relecteur fusionne après approbation, en **squash** ; l'auteur ne fusionne jamais sa propre PR.

### Ce que le relecteur regarde

- **Comportement** : le code fait-il ce que l'Issue demande, y compris les cas d'erreur ?
- **Tests** : existent-ils, échouent-ils sans le code, couvrent-ils les cas limites ?
- **Noms** : un nom de fonction ou de variable se comprend-il sans lire son corps ?
- **Couches** : `domain/` n'importe rien d'extérieur (ni FastAPI, ni SQLAlchemy, ni OpenCV, ni paho) ;
  les adaptateurs dépendent du domaine, jamais l'inverse.
- Pas le formatage : les outils le vérifient.

## Vérifications automatiques (bloquent la fusion)

| Vérification | Outil | Bloque si |
|---|---|---|
| Style et format | `ruff`, `black`, `mypy`, `eslint` | une erreur |
| Tests | `pytest`, `vitest` | un échec |
| Couverture | `pytest-cov` | `domain/` + `application/` sous 80 % |
| Qualité | SonarQube | nouveaux bugs, vulnérabilités ou duplication au-dessus du seuil |
| Déploiement | `helm lint`, `kubeconform`, `terraform validate` | manifeste invalide |
| Relecture | CODEOWNERS | pas d'approbation du responsable du dossier |

## Définition de « terminé »

1. Tests écrits d'abord, qui passent ; CI verte.
2. Relu et fusionné par quelqu'un d'autre.
3. Fonctionne dans la pile locale (`make up`) et, dès la semaine 7, déployé par ArgoCD.
4. README, contrat ou ADR mis à jour si le comportement change.

## Conventions communes

- Python 3.12, `ruff` + `black` + `mypy`, dépendances figées ; Node 20 pour le dashboard.
- Dates en ISO 8601 UTC ; clés JSON en `snake_case`.
- Configuration uniquement par variables d'environnement, listées dans `config.py` et `.env.example`.
- Images Docker : `ghcr.io/<org>/<composant>:<sha-du-commit>` ; `latest` n'est jamais déployé.
- **Aucun secret dans Git** : `.env` en local, Secrets Kubernetes dans le cluster.
- Un contrat doit changer ? Ouvrez la PR sur `contracts/` **avant** d'écrire du code dessus.
