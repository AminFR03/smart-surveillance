# Guide de Contribution – Fog-Edge (Personne 2)

## 1. Règles d'Équipe et Revue de Code

- **Cercle de relecture** : Je suis relu par **Personne 1 (P1)** et je relis le code de **Personne 3 (P3)** sous 24 heures.
- **Taille maximale des PR** : Moins de 400 lignes de code par pull request.
- **Durée de vie d'une branche** : 2 jours ouvrés maximum (`feat/edge-<sujet>` ou `fix/edge-<sujet>`).
- **Convention de commit** : *Conventional Commits* (`test:`, `feat:`, `refactor:`, `docs:`, `chore:`). Commits `test:` impérativement avant `feat:` (TDD).

---

## 2. Cycle de Développement TDD

1. **Écrire un test qui échoue** :
   ```bash
   pytest tests/unit/test_mon_composant.py
   ```
2. **Implémenter le code minimal** dans `domain/` ou `application/` pour faire passer le test.
3. **Refactoriser** et vérifier le typage strict :
   ```bash
   make type-check
   make lint
   ```
4. **Vérifier la couverture de tests** (objectif >= 80 %) :
   ```bash
   make test
   ```

---

## 3. Définition de « Terminé » (*Definition of Done*)

Une tâche est considérée comme achevée lorsque :
- [x] Les tests unitaires et de contrat passent à 100 %.
- [x] La couverture sur `domain/` et `application/` est supérieure ou égale à 80 %.
- [x] Aucune erreur `mypy` strict sur `domain/` et `application/`.
- [x] Les contrats partagés (`contracts/`) sont respectés et validés par JSON Schema.
- [x] La PR est approuvée par P1.
