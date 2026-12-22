# Rapport QA BE-010-a – backend

**Date :** 2026-12-22
**Commit examiné :** 0b356eb (branche `fix/BE-010-a-rotation-cles`, base 80fe317)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

Suite de `docs/qa/BE-010-backend.md` (MAJEUR 2 : absence de commandes de rotation ; MINEUR 3 : remise à zéro de `phone_verified_at`).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Remise à zéro fiable (chargement partiel, `update`, `bulk_update`) | 01cf172 | 7642de4 | oui |
| Commandes `rotate_encryption_keys` / `rebuild_phone_hashes` | 01cf172 | 40817da | oui |

Preuve d'échec initiale présente et cohérente : oui. Les tests du commit 01cf172 exécutés sur le code de base donnent bien `21 failed, 8 passed`, comme dans le handoff. Les 8 verts d'emblée sont des garde-fous de non-régression. Entre 01cf172 et HEAD, seules deux lignes de test ont disparu (imbrication `with` fusionnée par ruff) ; aucun test affaibli. Aucun `skip`/`xfail`.

Mutation (sur copie, 9 mutants) : 8 tués (écriture en dry-run, idempotence du recalcul, rechiffrement conditionnel, collisions, empreintes inattendues, `CASE` de conservation de la vérification, garde `bulk_update`, relecture de l'empreinte en chargement partiel). 1 survivant : retirer `FOR UPDATE` (voir M1).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` (conteneur, base dédiée) | 1028 passés, 2 échecs sans lien avec la branche (voir note) ; couverture 98,7 % ; `key_rotation.py` 100 %, commandes 97-100 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 259 fichiers formatés |
| Typage | `mypy .` | Success, 259 fichiers |
| Sécurité | `bandit -r apps config -ll` hors tests | aucune alerte ; 4 `# nosec B608` examinés (voir §4) |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `test_openapi` avec le dépôt monté | OK (schéma inchangé, aucun endpoint touché) |

Note : `test_signature_vectors_are_frozen_with_the_test_key` (apps/shops) échoue dans mon conteneur ; la branche ne touche pas `apps/shops` et le handoff annonce 1030 verts. Écart d'environnement (image réutilisée), pas un défaut de la tâche. `test_committed_schema_is_up_to_date` échoue seulement quand `/openapi` n'est pas monté ; vert avec le dépôt monté. `pip-audit` non lancé (pas de changement de dépendance).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Rechiffrement, lecture avec la seule nouvelle clé | `test_rotation_makes_data_readable_with_the_new_key_only` | oui |
| Lots, idempotence, dry-run sans écriture | `test_rotation_works_in_small_batches`, `test_rotation_is_idempotent`, `test_*_dry_run_writes_nothing` | oui |
| Recalcul des `phone_hash`, recherche et doublon refusé ensuite | `test_rebuild_makes_phone_lookup_work_with_the_new_key` | oui |
| Ancienne clé par variable d'environnement uniquement | `test_rebuild_old_key_cannot_be_given_on_the_command_line`, `..._too_short_old_key` | oui |
| Ligne illisible, collision : intactes, identifiant seul, erreur finale, reste traité | `test_rotation_reports_unreadable_rows_and_fails`, `test_rebuild_reports_collisions_without_data_and_continues` | oui |
| Aucune donnée personnelle ni clé en sortie | `test_rotation_output_has_no_personal_data`, `test_rebuild_output_has_no_personal_data_nor_keys` | oui |
| `phone_verified_at` remis à zéro quel que soit le chemin | `test_phone_verification_reset.py` (partiel, `update`, `bulk_update`, instance manuelle, service, admin) | oui |

## 4. Points examinés
- **Lots / transactions / verrous :** lecture par `pk` croissant, `LIMIT`, une transaction par lot, `FOR UPDATE` hors dry-run ; collision gérée par savepoint (`atomic` imbriqué) sans casser le lot. Écriture en SQL direct : ni `save()` ni signaux, `phone_verified_at` intact.
- **SQL brut `nosec B608` :** identifiants issus de `_meta` et passés par `quote_name`, `where` constant interne, toutes les valeurs en `%s`. Aucune entrée utilisateur interpolée. Justifié.
- **Secrets :** l'ancienne clé n'est lue que dans `OLD_BLIND_INDEX_KEY` ; la sortie ne contient que compteurs et identifiants internes.
- **Durcissement `UserQuerySet` / `save()` :** actif seulement si `enforces_phone_integrity` ; les modèles historiques des migrations en sont exclus (`makemigrations --check` propre, migrations rejouées par la base de test). Aucun appelant de production de `update(phone=)` / `bulk_update`.
- **Procédure du handoff :** cohérente (sauvegarde, dry-run, fenêtre de maintenance pour `BLIND_INDEX_KEY`, codes OTP en cours invalidés, clé ancienne conservée tant que `illisibles > 0`).

## 5. Problèmes
### [MINEUR] M1 – `FOR UPDATE` non couvert par un test
- **Où :** `backend/apps/accounts/key_rotation.py:~63-70` (`lock=not dry_run`)
- **Observé :** le mutant `lock=False` survit ; aucun test de concurrence.
- **Attendu :** un test (deux connexions) prouvant qu'une écriture concurrente n'est pas écrasée par le rechiffrement.

### [MINEUR] M2 – Collision de deux lignes à recalculer non détectée en simulation
- **Où :** `key_rotation.py` (`_write_hash`, branche `dry_run`)
- **Observé :** limite déjà documentée au handoff §7 ; le dry-run peut annoncer 0 collision alors que l'exécution réelle en trouve.
- **Attendu :** le mentionner dans la procédure (« le dry-run ne garantit pas l'absence de collision »).

### [MINEUR] M3 – Pas de vérification de cohérence au démarrage
- **Observé :** une `BLIND_INDEX_KEY` modifiée sans exécuter la commande casse silencieusement les connexions (limite documentée, hors périmètre).
- **Attendu :** tâche de suivi (contrôle d'un échantillon d'empreintes au démarrage ou en santé).

### [MINEUR] M4 – Clés Redis OTP et quotas non nettoyés par `rebuild_phone_hashes`
- **Observé :** les clés `otp:code:<hash>` / `otp:quota:phone:<hash>` de l'ancienne empreinte restent orphelines jusqu'à expiration (documenté côté utilisateur, pas côté exploitation).
- **Attendu :** préciser dans la procédure que ces clés expirent seules (TTL), ou les purger.

## 6. Tâches de suivi proposées
- Test de concurrence pour le verrouillage par lot (M1).
- Compléter la procédure d'exploitation (M2, M4) ; contrôle de cohérence des empreintes (M3).
- Rappel (hors tâche) : la migration 0003 (M3 du rapport BE-010) reste à traiter par ailleurs.
