# Rapport QA BE-021-b – backend

**Date :** 2026-12-22
**Commit examiné :** f674de3 (`git log fix/BE-021-a-choix-medias..fix/BE-021-b-purge-sure`, 3db82b4 → f674de3)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| M2 préfixes refusés, M1 échecs par objet, réessais, traces, m3 voisins | 23c23f2 (squelettes sans comportement) | b6f185d | oui |
| m1 `failed -> uploaded` réservé à `storage_error` | 4333588 | b6f185d | oui |
| m2 (filtre READY), m6 (ICC non RGB) | fba6bf1 (+ b03421e) | aucun (caractérisation, comportement déjà présent) | oui, justifié |

Preuve d'échec initiale présente et cohérente : **oui**. Vérifié par extraction de 4333588 (qui contient tous les tests rouges sur les squelettes de 23c23f2) : 43 failed, 200 passed, sur des assertions (`DID NOT RAISE InvalidPrefixError` x23, `ValueError` x5, `InvalidMediaTransitionError` x5, `ObjectDeletionError` x2, `assert [1000, 1000, 104] == [1000, 1000, 100]`, `assert 1 == 3`, `assert 0 == 1`...), aucune erreur d'import. Chiffre identique au handoff. À fba6bf1 : seuls les tests des commits précédents échouent encore, les tests m2/m6 sont verts.

Mutations (copie de HEAD, suite `apps/listings`, base 248 verts) : tous les mutants sont tués.
| Mutant | Résultat |
|---|---|
| `fullmatch` -> `match` | 6 échecs |
| plus de levée d'`ObjectDeletionError` | 2 échecs |
| garde `failed -> uploaded` retirée | 5 échecs |
| `ObjectDeletionError` plus classée erreur de stockage | 4 échecs |
| log `media_cleanup_gave_up` rétrogradé | 1 échec |
| plus de nettoyage tardif d'un média `deleted` | 2 échecs |

Tests supprimés (2 dans `test_storage.py`) : ils utilisaient des préfixes arbitraires (`media/a/`, `many/`) désormais interdits par conception ; leurs comportements (suppression ciblée, pagination) sont repris, plus stricts, dans `test_purge_safety.py` (suppression ciblée, voisin intact, 2100 objets en 3 pages). Pas de perte de couverture. `test_state_machine.py` : `(FAILED, UPLOADED)` retiré de la liste générique, remplacé par un test d'interdiction (4 raisons) et un test d'autorisation pour `storage_error` : justifié.

## 2. Résultats automatiques
Exécutés dans le conteneur de l'image backend (Dockerfile de la branche), projet compose dédié `qa021bqa`.
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 1244 passed, 98,57 % (storage 97 %, services 99 %, models 98 %, tasks 100 %) |
| Lint / format | `ruff check . && ruff format --check .` | OK |
| Typage | `mypy .` | OK (276 fichiers) |
| Sécurité | `bandit -q -r apps config -x '*/tests/*'` | aucun résultat |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` + diff | valide, identique à `openapi/schema.yml` |
| schemathesis / front | non applicable (aucun endpoint modifié) | — |

Vérification réelle sur MinIO dédié (utilisateur restreint avec `Deny s3:DeleteObject` sur `media/<id>/400.webp`) :
- 22 préfixes hostiles (vide, `/`, espace avant/après, `\n` final, majuscules, UUID sans tirets, accolades, chiffre arabe-indien, chiffre pleine chasse, espace de largeur nulle, `\x00`, `*`, `masters/<id>/`, `masters/<id>.webp`, `masters/<id>-x`, `urn:uuid:`) : tous refusés (`InvalidPrefixError`), aucun objet supprimé.
- `delete_prefix(media/<id>/)` avec l'utilisateur restreint : `ObjectDeletionError((clé protégée, 'AccessDenied'))`, message sans détail fournisseur ; les autres tailles supprimées ; voisins `media/<id>-copy/`, `media/<autre id>/`, `masters/<autre>`, `uploads/` intacts. Rejeu avec droits complets : clé protégée supprimée.

## 3. Couverture des critères d'acceptation (constats de BE-021-a)
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| M2 `delete_prefix("")` ne supprime rien, seuls `media/<uuid>/` et `masters/<uuid>` acceptés | `test_delete_prefix_refuses_anything_but_a_media_prefix` (23 cas), `..._accepts_the_exact_master_prefix`, `test_prefix_builders_*` ; revu : `fullmatch`, classes ASCII, source unique `media_prefix`/`master_prefix` ; fuzz réel ci-dessus | oui |
| M1 échecs par objet signalés après toutes les pages, sans fuite | `test_a_per_object_failure_raises_a_typed_error_without_leaking_details`, `test_a_failure_on_one_page_does_not_stop_the_other_pages_and_is_reported`, `test_pagination_over_a_thousand_objects_*` | oui |
| M1 réessais bornés puis trace `media_purge_gave_up` | `test_the_purge_task_retries_*`, `test_the_purge_task_gives_up_after_bounded_retries_and_leaves_a_structured_trace` | oui |
| M1 worker tardif rejoué puis `media_cleanup_gave_up` | `test_a_late_worker_whose_cleanup_fails_is_retried_*`, `test_a_late_worker_that_cannot_clean_up_leaves_a_structured_trace` | oui |
| m1 garde dans le modèle | `test_state_machine.py` (4 refus, 1 autorisation) ; mutant tué | oui |
| m2 aucune régénération hors READY | `test_a_not_ready_media_is_never_regenerated_even_with_a_master_copy` | oui |
| m3 voisin de préfixe intact | `test_purging_a_media_leaves_a_neighbouring_prefix_untouched` | oui |
| m6 profils ICC non RGB | `test_color_profile.py` (Lab, gris, CMJN) | oui (substitut Lab documenté) |

Bug « nettoyage d'un média `deleted` rejoué par `process_media` » : la branche DELETED agit hors transaction, ne change jamais d'état, est idempotente (suppression d'objets absents sans erreur) ; la section atomique ne fait que lire l'état sous verrou puis relâche avant `_delete_objects`. Pas de régression constatée ; mutant tué. Sécurité : aucune donnée personnelle dans les logs (`media_id`, `user_id`, nombre d'objets, codes d'erreur).

## 4. Problèmes
### [MAJEUR] Un objet non supprimable bloque la purge RGPD des médias suivants du même compte
- **Où :** `backend/apps/listings/services.py:250-261` (`purge_user_media`) et `tasks.py:63-71`.
- **Observé :** la boucle sur les médias s'interrompt à la première `ObjectDeletionError`. À chaque réessai elle repart du premier média et échoue au même endroit ; après abandon (`media_purge_gave_up`), les médias suivants n'ont jamais été nettoyés (seul l'état `deleted` des précédents est posé). Constat par lecture du code, non rejoué en test.
- **Attendu :** traiter chaque média indépendamment, collecter les échecs puis lever à la fin (comme `delete_prefix` le fait pour les pages).
- **Reproduire :** compte avec 2 médias, refuser `DeleteObject` sur une clé du 1er, lancer `purge_user_media` : les objets du 2e subsistent.
- **Suite :** tâche de suivi (cause héritée de BE-021-a, non aggravée par ce correctif).

### [MINEUR] `master_prefix` et `_canonical_id` : `master_key` non aligné
- **Où :** `models.py:52`, `models.py:58`. `master_prefix` n'est utilisé qu'en test/validation ; `master_key(media_id)` n'applique pas la validation canonique. Dette de cohérence, pas de risque.

### [MINEUR] Ligne `services.py:130` (retour si média introuvable dans `give_up_processing`) non couverte.

### [MINEUR] m4 (régénération non identique au premier passage) et m5 (planification de `retry_failed_media`, validation de `MEDIA_RETRY_WINDOW_HOURS`) toujours ouverts, annoncés par le handoff.

## 5. Tâches de suivi proposées
- Isoler les échecs par média dans `purge_user_media` (MAJEUR ci-dessus), avec test à deux médias.
- Alerte sur `media_purge_gave_up` / `media_cleanup_gave_up` (BE-001-b).
- Traiter m4, m5 ; aligner `master_key` sur `master_prefix` ou retirer ce dernier.
