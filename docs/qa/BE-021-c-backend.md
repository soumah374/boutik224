# Rapport QA BE-021-c – backend

**Date :** 2026-12-22
**Commit examiné :** 60db5b1 (`git log origin/fix/BE-021-b-purge-sure..HEAD` : cf75ff1, ed9bb47, 60db5b1)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Isolation par média, `remaining_media`, reprise des seuls échecs, idempotence, concurrence, erreur non liée au stockage, abandon de la tâche, `master_key`/`variant_key` validés, `give_up_processing` inconnu | cf75ff1 (+ ed9bb47, correction de la garde anti-récursion du faux, avant tout code de production) | 60db5b1 (+ migration `0003_media_purged_at`) | oui |
| Erreur du fournisseur (`OSError`) sur un média : comptée, les autres purgés | ajouté dans 60db5b1 (même commit que le correctif) | 60db5b1 | non strict : 1 test ajouté avec le correctif (voir mineur 3) |

Preuve d'échec initiale présente et cohérente : **oui**. Rejouée sur une copie jetable de ed9bb47 (tests de cf75ff1+ed9bb47, code de BE-021-b) : **9 failed, 2 passed**, chiffre identique au handoff (verts d'emblée : réussite de la tâche après levée de l'échec, `give_up_processing` inconnu). Assertions réelles (`assert not (left & keys_of(second))`, `remaining_media` absent, `DID NOT RAISE ValueError`...), aucune erreur d'import. Remarque : sur une passe en ordre aléatoire, 2 tests de plus étaient verts (7 failed, 4 passed) car l'ancien code itère sans ordre ; sans conséquence sur le code final (tri par `created_at`).

Mutations (copie de HEAD, `apps/listings` ou fichiers de purge) :
| Mutant | Résultat |
|---|---|
| plus de relecture de `purged_at` sous verrou | tué (1 échec) |
| plus de `try/except` par média | tué (1 échec) |
| `purged_at` posé avant la suppression des objets | tué (1 échec) |
| `purged_at` jamais posé | tué (3 échecs) |
| `remaining_media` retiré du log | tué (1 échec) |
| décompte `remaining + 1` | tué (4 échecs) |
| erreur non liée au stockage avalée | tué (1 échec) |
| filtre `purged_at__isnull=True` retiré de la liste | survit : mutant équivalent (la relecture sous verrou rend le filtre redondant, la liste n'est qu'une optimisation) |
| `order_by("created_at")` retiré | survit : l'ordre n'est pas une règle métier, test non nécessaire |

## 2. Résultats automatiques
Conteneur de l'image backend construite sur HEAD, base PostGIS et Redis dédiés `qa021c-*`, moto pour S3, `openapi/` monté.
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 1256 passed, 98,55 % (services 99 %, models 98 %, tasks 100 %, storage 97 %) ; lignes non couvertes de `services.py` : 148, 367, préexistantes |
| Lint / format | `ruff check . && ruff format --check .` | OK (277 fichiers) |
| Typage | `mypy .` | OK (277 fichiers) |
| Sécurité | `bandit -q -r apps config -x '*/tests/*'` | aucun résultat |
| Migrations | `makemigrations --check --dry-run` | aucun changement ; `migrate listings 0002` -> `0003` -> `0002` -> `0003` OK |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` + `diff` avec `openapi/schema.yml` | identique |
| schemathesis / front | non applicable (aucun endpoint modifié) | — |

Migration : `ALTER TABLE listings_media ADD COLUMN purged_at timestamptz NULL` (`sqlmigrate`) : colonne nullable sans défaut, opération instantanée sur PostgreSQL, sans réécriture de table ni verrou long, réversible. Cas des médias déjà `deleted` avant la migration : `purged_at` nul, donc re-nettoyés une fois par le prochain passage de purge (suppression idempotente), puis marqués ; vérifié (scratch : média passé `deleted` à la main, objets effacés, `purged_at` posé).

Vérification sur MinIO réel (conteneur dédié, utilisateur sans droit `s3:DeleteObject` sur `media/<id1>/400.webp`) : 3 médias, le 1er non supprimable.
- Passage 1 : `PurgeIncompleteError`, `remaining_media = 1` ; seul reste `media/<id1>/400.webp` ; médias 2 et 3 entièrement purgés, `purged_at` posé ; média 1 `deleted`, `purged_at` nul.
- Passage 2 (même droits) : média 1 seul retraité, même erreur, `remaining_media = 1`, rien d'autre retouché.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Un échec sur un média n'empêche pas les autres | `test_a_failure_on_the_first_media_does_not_stop_the_following_ones`, `test_several_failing_media_are_all_counted_and_all_others_are_purged` ; MinIO réel | oui |
| Reprise : seuls les médias en échec sont retraités | `test_a_retry_purges_the_failed_media_and_does_not_touch_the_others_again` (préfixes traités == [échec]) ; MinIO réel | oui |
| Idempotence | `test_a_purge_that_fully_succeeded_is_not_run_again` | oui |
| `PurgeIncompleteError.remaining_media`, sans clé ni identifiant | `test_the_error_reports_the_number_of_media_left_without_any_key` ; mutants tués | oui |
| Log `media_purge_gave_up` : `remaining_media`, sans clé ni identifiant | `test_the_task_gives_up_with_the_number_of_media_left_and_no_key` ; sortie observée : `user_id`, `failed_objects`, `error_codes`, `remaining_media` | oui |
| Concurrence : média purgé entre-temps non retraité | `test_a_media_purged_by_a_concurrent_run_meanwhile_is_not_processed_again` ; mutant « plus de relecture sous verrou » tué | oui |
| Erreur non liée au stockage ou erreur fournisseur : décomptée / n'empêche pas les autres | `test_a_non_storage_error_on_one_media_...`, `test_a_provider_error_on_one_media_is_counted_...` | oui |
| Tâche : réussite après levée, réessais bornés puis abandon | `test_the_task_succeeds_once_the_failure_is_lifted`, `test_the_task_gives_up_...` ; scratch : `Retry in 5s` observé | oui |
| Mineur 1 de BE-021-b : validation harmonisée | `test_master_key_applies_the_same_identifier_validation_as_master_prefix` (`master_key` et `variant_key` refusent `../x`) ; `variant_key` et `master_key` passent par `media_prefix`/`master_prefix` | oui |
| Mineur 2 de BE-021-b : couverture de `give_up_processing` | `test_giving_up_on_an_unknown_media_is_a_no_op` | oui |

Verrouillage et concurrence (revue + scratch) : la transaction (`services.py:266-271`) ne contient que le verrou, la relecture de `purged_at` et la transition vers `deleted` ; les suppressions réseau sont hors transaction (l.272). Fenêtres examinées :
- Mort du processus entre `deleted` et la pose de `purged_at` (l.273) : `purged_at` reste nul, le média n'est pas considéré comme purgé ; la tâche est rejouée (`CELERY_TASK_ACKS_LATE = True`) et retraite ce seul média. Rejoué en scratch (faux qui lève après la suppression des objets du média 1) : état `deleted` + `purged_at` nul, médias suivants purgés, second passage purge tout et pose tous les marqueurs.
- Deux purges simultanées : les deux peuvent passer le verrou avant que la première n'ait posé `purged_at` ; les deux suppriment (idempotent, suppression d'objets absents sans erreur) : doublon inoffensif, aucune perte ni état incohérent.
- Worker `process_media` en retard : `uploaded -> ready` est sous verrou et refusé si `deleted` ; il nettoie lui-même (code de BE-021-b, inchangé). Pas de régression.

## 4. Problèmes
### [MINEUR] Un média supprimé entre la liste et le verrou fait échouer la tâche sans réessai
- **Où :** `backend/apps/listings/services.py:267` (`Media.objects.select_for_update().get(pk=media_id)`) et l.290-299
- **Observé :** si la ligne `Media` disparaît entre la liste et le verrou (suppression en cascade), `Media.DoesNotExist` est traité comme « erreur inattendue » : les autres médias sont purgés, puis l'exception est levée, la tâche échoue sans réessai (scratch : `RAISED DoesNotExist`).
- **Attendu :** un média absent est déjà « purgé » : l'ignorer (`except Media.DoesNotExist: return`).
- **Reproduire :** faux de `_purge_one` qui supprime la ligne du premier média avant d'appeler le vrai. Aucun chemin applicatif actuel ne supprime physiquement un `Media` (anonymisation seulement) : risque faible.

### [MINEUR] Mélange d'erreurs : l'erreur « inattendue » masque l'échec de stockage, qui n'est plus réessayé
- **Où :** `backend/apps/listings/services.py:298-301`
- **Observé :** si un média échoue sur le stockage et un autre sur une erreur non liée au stockage, seule la seconde est levée (scratch : `MIXED raised ValueError`) ; la tâche ne réessaie pas, le média en échec de stockage garde `purged_at` nul sans relance automatique. Le même cas se produit pour une erreur inattendue seule (aucune reprise automatique ; cohérent avec la règle « toute autre exception remonte »).
- **Attendu :** documenter ce comportement ou lever `PurgeIncompleteError` en chaînant l'erreur inattendue pour que les échecs de stockage soient réessayés.
- **Suivi lié :** aucune commande ni tâche planifiée ne relance les comptes dont des médias `deleted` ont `purged_at` nul (échec définitif, perte de la tâche). Le marqueur rend cela possible : tâche de balayage (ou commande de gestion) `Media.objects.filter(status="deleted", purged_at__isnull=True)` + alerte sur `media_purge_gave_up` (déjà ouverte dans le handoff).

### [MINEUR] Un test ajouté dans le commit du correctif, sans rouge préalable
- **Où :** `backend/apps/listings/tests/test_purge_isolation.py:204-220` (`test_a_provider_error_on_one_media_is_counted_and_the_others_are_purged`)
- **Observé :** ajouté dans 60db5b1 avec le code, donc sans échec initial démontré. Justifié car il caractérise un comportement de la même fonction (couvre la branche `is_storage_error`) et il est signalé dans la consigne de revue ; mais l'écart à « `test(...)` avant `feat(...)` » doit rester exceptionnel. Le second test ajouté (`test_master_key_...` complété par la ligne `variant_key`) est une extension d'assertion d'un test déjà rouge.
- **Attendu :** commit `test(...)` séparé et antérieur. Vérifié : mutant « erreur non liée au stockage avalée » tué ; test utile.

## 5. Tâches de suivi proposées
- Ignorer un média disparu dans `_purge_one` (mineur 1) et décider du sort des erreurs mêlées (mineur 2).
- Balayage planifié des médias `deleted` à `purged_at` nul + alerte sur `media_purge_gave_up` (déjà ouverte).
- Reste ouverts de BE-021-b : m4, m5.
- Note : l'image Docker `qa021c-api` n'a pas pu être supprimée (un conteneur d'un autre agent partage le même identifiant d'image) ; conteneurs, réseau et dossiers `qa021c-*` supprimés.
