# Rapport QA BE-021-a – backend

**Date :** 2026-12-22
**Commit examiné :** 453be6b (branche `fix/BE-021-a-choix-medias`, de 89ce80a à 453be6b, base `feat/BE-021-medias-miniatures`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Résumé : les six décisions validées (H5, H6, H7, cycle de vie, H3/H9, n3) sont appliquées et vérifiées en exécution, y compris sur un MinIO réel dédié. Deux défauts de robustesse de `ObjectStorage.delete_prefix` (MAJEUR, sans chemin d'appel exploitable aujourd'hui) deviennent des tâches de suivi ; aucun critère d'acceptation n'est manqué.

## 1. Discipline TDD
Chaque commit `test` a été extrait (`git archive`) et exécuté seul contre le code parent : tous échouent sur des assertions, aucun sur une erreur d'import.
| Comportement | Commit test | Commit feat | Ordre | Rouge constaté (QA) |
|---|---|---|---|---|
| H7 envoi réservé aux pros | 4d12bab | d475260 (+ 7213a5c format) | oui | 5 failed, 3 passed : `assert 201 == 403`, `200 == 403` |
| H6 conversion sRGB | fa571db (+ 5b2a4ae typage) | 09d73f1 | oui | 5 failed, 3 passed : `close((198,79,42),(228,79,32))`, `assert False` |
| H5 maîtresse, régénération, commandes | 29ea851 | b0eabb8 | oui | 15 failed, 9 passed : `objet absent : masters/...`, `DID NOT RAISE ValueError/ConnectionError`, `assert False is True` |
| H5 purge des tailles ajoutées | 1a3fff9 | a4454df | oui | 1 failed, 178 passed : `assert not True` |
| n3 reprise `storage_error` + transition | b7083f5 | 87df2b3 | oui | 7 failed, 41 passed : `assert 0 == 1`, `InvalidMediaTransitionError` |
| Règle ILM `uploads/` | 6d75342 | fdd5729 | oui | 2 failed : `assert None` |

Les squelettes des commits `test` ne contiennent aucun comportement (renvoient `False` / `0`). Preuve d'échec du handoff cohérente avec mes exécutions : oui.
Écarts (déclarés au handoff, MINEUR) : `test_the_command_refuses_a_malformed_media_id` et les deux tests `delete_prefix` de `test_storage.py` arrivent avec le commit `feat`. Modification de `test_state_machine.py` (paire `failed -> uploaded` de interdite à autorisée) : justifiée par n3, et la transition n'ouvre rien d'autre (voir mutants ci-dessous).

Mutation (manuelle, sur copie jetable ; 18 mutations, tests de listings ciblés) :
| Mutation | Résultat |
|---|---|
| `complete_upload` sans contrôle pro ; quota avant le contrôle pro | tués |
| original supprimé même sur `storage_error` | tué |
| reprise sans fenêtre / sans `head` de l'original / sans événement outbox | tués |
| reprise sans filtre `failure_reason` seul, ou sans garde sous verrou seule | survivent (garde redondante : mutants équivalents) ; **les deux retirés ensemble : 4 tests échouent** (`test_other_failures_are_never_retried`) |
| purge sans suppression de la maîtresse ; sans `delete_prefix` | tués |
| pas de `_to_srgb` ; maîtresse non écrite avant `ready` ; plafond 2048 -> 4096 | tués |
| maîtresse sous `media/` (lisible anonymement) | tuée |
| `failed -> ready` ouvert ; `deleted -> uploaded` ouvert | tués (`test_state_machine`) |
| règle ILM 1 jour -> 3 jours | tuée |
| `regenerate_variants` sans filtre `status=READY` | **survit** (m2) |
| préfixe de purge sans `/` final | **survit** (m3) |

## 2. Résultats automatiques
Exécutés dans un conteneur de l'image `backend-api` (worktree monté, PostGIS/Redis/MinIO dédiés, projet `qa021a`, ports distincts).
| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | **1195 passed**, couverture **98,55 %** (listings : imaging 94 %, services 99 %, storage 97 %, commande regenerate 96 %) |
| Lint / format | `ruff check . ; ruff format --check .` | OK (275 fichiers) |
| Typage | `mypy .` | Success, 275 fichiers |
| Sécurité | `bandit -q -r apps config -x '*/tests/*'` | aucun problème. `pip-audit` absent de l'image : non exécuté (pas de dépendance ajoutée par la tâche) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis diff avec `openapi/schema.yml` | valide, schéma identique au fichier commité |
| schemathesis | API non lancée | non exécuté |
| Bundle / Lighthouse / Playwright | — | sans objet (backend) |
Le test QR dépendant de `SHOP_QR_SIGNING_KEY` passe avec la clé du compose : hors périmètre.

## 3. Couverture des critères d'acceptation
| Décision | Test qui la couvre | OK |
|---|---|---|
| H5 maîtresse privée `masters/<id>.webp`, WebP, <= 2048, jamais agrandie, sRGB, sans EXIF/GPS/XMP/ICC, orientée | `test_master_copy.py` (stockée, plafond/agrandissement, sans métadonnées, orientation) | oui |
| H5 média pas `ready` sans maîtresse ; original toujours supprimé | `test_the_media_is_not_ready_until_the_master_is_stored` (mutant tué) | oui |
| H5 régénération idempotente, tailles hors 16-2048 refusées, sans maîtresse -> `False`, suppression concurrente sans orphelin, commande | `test_master_copy.py` | oui (sauf filtre de statut : m2) |
| H5 purge RGPD et worker tardif : maîtresse + toutes tailles | `test_master_copy.py`, `test_account_deletion.py`, `1a3fff9` | oui |
| `delete_prefix` : voisin intact, > 1000 objets, rejouable | `test_storage.py` | partiel (M1, M2) |
| H6 sRGB avant suppression ICC ; absent/illisible | `test_color_profile.py` ; référence recalculée par moi (voir §6) | oui |
| H7 403 `not_professional` avant le quota, `complete` aussi, GET inchangé, OpenAPI | `test_pro_only.py` ; schéma | oui |
| Cycle de vie : règle `uploads/` 24 h, idempotente, jamais `media/` ni `masters/` | `test_dev_lifecycle_rule.py` ; MinIO réel | oui |
| n3 : original gardé sur `storage_error`, reprise idempotente (outbox), lots de 500, fenêtre, original disparu ignoré, transition limitée | `test_storage_error_recovery.py`, `test_state_machine.py` | oui |
| H3, H9 : consignes frontend, aucun changement serveur | handoff §6 | oui |

## 4. Problèmes
### [MAJEUR] M1 – `delete_prefix` ignore les échecs par clé (RGPD)
- **Où :** `backend/apps/listings/storage.py` (`S3ObjectStorage.delete_prefix`), appelé par `services._delete_objects`.
- **Observé :** `delete_objects(..., Quiet=True)` répond 200 avec une liste `Errors` quand certaines clés ne peuvent pas être supprimées ; la réponse n'est jamais lue. Reproduit en stubbant `delete_objects` pour renvoyer `AccessDenied` : `delete_prefix` rend `None`, aucune exception, l'objet reste.
- **Attendu :** lever une exception (la tâche de purge est alors réessayée, comme pour `delete`), ou au moins consigner. Aujourd'hui `purge_user_media` peut se terminer « avec succès » en laissant des miniatures publiques d'un compte anonymisé.
- **Reproduire :** `S3ObjectStorage(...)._client.delete_objects` patché pour renvoyer `{"Errors":[{"Key":k,"Code":"AccessDenied"}]}` puis `delete_prefix("media/x/")`.

### [MAJEUR] M2 – `delete_prefix("")` efface tout le bucket
- **Où :** `storage.py`, `delete_prefix`.
- **Observé :** aucun garde sur le préfixe. Prouvé sur MinIO réel : `delete_prefix("")` supprime `media/`, `masters/` et `uploads/`. Le test existant (« préfixe vide ») ne vérifie que la relecture d'un préfixe déjà purgé.
- **Attendu :** refuser (`ValueError`) un préfixe vide ou ne finissant pas par `/` (ou hors liste `media/<uuid>/`). Le seul appelant actuel construit `media/<uuid>/` depuis une clé UUID : pas de chemin d'exploitation aujourd'hui, mais la méthode est publique du protocole de stockage et la décision produit demandait qu'un préfixe mal formé ne puisse pas effacer d'autres médias.
- **Reproduire :** `get_storage().delete_prefix("")` sur un bucket contenant des objets.

### [MINEUR] m1 – `transition_to(failed -> uploaded)` autorisé pour toute raison d'échec
`models.py` : la restriction à `storage_error` n'est que dans `retry_storage_failures` (double garde requête + verrou, testée). Un futur appelant de `transition_to` pourrait rouvrir un refus de type. Envisager de porter la condition dans le modèle.
### [MINEUR] m2 – Mutant survivant : `regenerate_variants` sans filtre `READY`
Aucun test ne fournit un média non prêt qui possède une maîtresse ; conséquence réelle limitée (une maîtresse n'existe que pour les médias `ready`, supprimée à la purge, et le post-contrôle couvre la course). Ajouter un test.
### [MINEUR] m3 – Mutant survivant : préfixe `media/<id>` sans `/`
Les UUID ayant une longueur fixe, aucun impact ; le cas « id préfixe d'un autre id » n'est testé qu'au niveau stockage, pas au niveau service.
### [MINEUR] m4 – Miniatures régénérées non identiques au premier passage
La première passe dérive les tailles de la maîtresse en mémoire, la régénération du WebP décodé (mesuré : octets différents pour la taille 600). Documenté au handoff ; idempotence entre régénérations testée.
### [MINEUR] m5 – Reprise n3 : pas de planification, fenêtre sur `created_at`, réglage non validé
Documenté (aucun beat pour ne pas empiéter sur BE-001-b). `MEDIA_RETRY_WINDOW_HOURS` n'est validé nulle part ; la fenêtre part de la création, non de l'échec. Un original conservé après `storage_error` (EXIF/GPS) vit au plus la durée de la règle `uploads/` (jusqu'à ~48 h chez un fournisseur qui arrondit à minuit UTC) : la règle de production reste obligatoire.
### [MINEUR] m6 – Profils ICC non RGB non convertis
`_to_srgb` ignore les profils CMYK/gris (image supposée sRGB ; CMYK converti par Pillow sans profil). Cas limite non testé ; comportement sûr (pas d'échec).

## 5. Tâches de suivi proposées
- **BE-021-b** : M1 et M2 (lever sur `Errors` ; refuser préfixe vide ou sans `/` final) avec tests ; m2 et m3 (tests de service).
- Planifier `retry_failed_media` et valider `MEDIA_RETRY_WINDOW_HOURS` (m5), avec BE-001-b/BE-005-a.
- Porter la restriction `failed -> uploaded` dans le modèle (m1) si d'autres appelants apparaissent.
- Runbook de production : règle `uploads/` obligatoire (reprise du constat n2), politique `GetObject` sur `media/*` seul.
- Mettre à jour le diagramme d'états (`failed -> uploaded` pour `storage_error`) quand `docs/specs/` existera.

## 6. Vérification réelle (MinIO dédié, 2026-12-22)
Pile `qa021a` (db, redis, minio + `minio-init` du dépôt), flux complet par les services (compte pro, `create_upload`, `POST` présigné d'un JPEG 3000x2000 portant un profil Adobe RGB, `complete_upload`, `process_media`) :
- Client : `NotProfessionalError not_professional`. Dépôt présigné : 204 ; média `ready` 3000x2000.
- Pixel de la couleur source (200,80,40) Adobe RGB : (229,80,32) sur les tailles 200, 1200 et la maîtresse. **Référence recalculée indépendamment** (matrices Adobe RGB / sRGB D65, gamma 2,2) : (229,6 ; 79 ; 31,9). Concordance.
- Tailles : 200x133, 1200x800 ; maîtresse 2048x1365 ; `icc_profile` et `exif` absents des trois ; original supprimé.
- Anonyme : `media/.../200.webp` 200 ; `masters/<id>.webp` 403 ; `uploads/...` 403 ; listage du bucket 403.
- Régénération (600, 400) : vraie, taille 400 créée ; purge RGPD : maîtresse, 200 et 400 supprimés, objet d'un préfixe voisin (`media/<8 premiers caractères>/`) intact.
- ILM : `mc ilm rule ls` : une règle `uploads/`, 1 jour, activée ; `minio-init` relancé : toujours une seule règle (`mc ilm rule export` confirmé). Expiration effective non attendue.
- Bruit : PNG bruité de 5,1 Mo -> maîtresse 1,4 Mo ; JPEG bruité -> 2 Mo ; très loin du plafond de lecture de 5 Mo de la régénération.
- Non rejoué sur MinIO réel : reprise n3 (couverte par moto, mutations tuées).
Environnement nettoyé (pile et fichiers temporaires supprimés).
