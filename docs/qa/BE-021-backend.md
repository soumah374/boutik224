# Rapport QA BE-021 – backend

**Date :** 2026-12-22
**Commit examiné :** ac8f2dc (branche `feat/BE-021-medias-miniatures`, commits 9adf397 test, 9542570 feat, 950b5e7 chore MinIO, ac8f2dc docs)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 4 · MINEUR : 7

Résumé : l'implémentation est solide sur le contrôle d'entrée (POST présigné, signature d'octets, ré-encodage WebP qui supprime EXIF/ICC/XMP/commentaires et charges polyglottes), les droits et la configuration de production. Un défaut de concurrence rend `process_media` non idempotent en cas de redélivrance concurrente : un média `ready` peut basculer en `failed` (état final) alors que l'original est déjà supprimé. Il est corrigeable en quelques lignes ; les autres constats sont des tâches de suivi.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| URL présignée, refus type/taille, quota | 9adf397 | 9542570 | oui |
| Complete (contrôle, idempotence, tiers 404) | 9adf397 | 9542570 | oui |
| Worker : 3 tailles WebP, EXIF, orientation, idempotence, reprise | 9adf397 | 9542570 | oui |
| Machine d'états (4 autorisées, 12 interdites) | 9adf397 | 9542570 | oui |
| Réglages prod (config incomplète, http, clés dev) | 9adf397 | 9542570 | oui |
| Boucle complète présigné → complete → worker, endpoint public distinct, quota si Redis tombe, objet disparu, objet trop gros au traitement, GIF, palette, type déclaré ≠ réel à `complete` | **9542570 (avec le code)** | 9542570 | **non** (voir M3) |

Preuve d'échec initiale : reproduite en extrayant 9adf397 seul (`git archive`) : `ImportError: cannot import name 'storage' from 'apps.listings'` dès le chargement du conftest. Cohérente avec le handoff, mais c'est une erreur de collecte : elle ne prouve l'échec d'aucun test individuel.

Mutation manuelle : suppression des deux `info = {}` de `imaging.py` : aucun test ne casse (Pillow 13 ne réécrit pas EXIF/ICC sans paramètre explicite), la défense en profondeur n'est donc pas protégée (m3). `mutmut` non lancé (module non installé dans l'image, durée disproportionnée) ; mutation manuelle des règles critiques (signature d'octets, limite de taille, EXIF) : les tests échouent bien.

## 2. Résultats automatiques
Exécution dans un conteneur dédié `backend-api` (base PostGIS et Redis jetables, S3 moto) pour ne pas gêner les autres agents.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 1081 passés, 1 échec hors périmètre (`shops/test_qr_hardening::test_signature_vectors_are_frozen_with_the_test_key` : dépend de `SHOP_QR_SIGNING_KEY` du compose ; vert avec cette variable, 60/60) ; couverture totale 98,58 % |
| Lint / format | `ruff check . && ruff format --check .` | OK (263 fichiers) |
| Typage | `mypy .` | Success, 263 fichiers |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` ; `pip-audit` | bandit : rien. pip-audit : 12 alertes, toutes sur `pip` (outil installé dans l'image, pas une dépendance du projet) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis diff avec `openapi/schema.yml` | identique, schéma valide, 3 routes `/api/v1/media/` |
| schemathesis | non lancé (API non démarrée sur la branche) | n/a |
| MinIO réel (instance dédiée, images Chainguard) | script de QA | voir §3 bis |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Fichier non image refusé | `test_refuses_non_image_types`, `test_complete_rejects_a_non_image_even_with_an_image_content_type`, `test_corrupted_image_marks_the_media_failed` | oui |
| > 5 Mo refusé (déclaration, stockage, `complete`, worker) | `test_refuses_files_over_five_megabytes`, `test_presigned_post_carries_limits_and_a_ten_minute_expiry`, `test_complete_rejects_an_oversized_object`, `test_object_over_the_limit_at_processing_time_is_refused` | oui ; imposé aussi par MinIO réel (400) |
| URL présignée 10 min | `test_returns_a_presigned_post_valid_ten_minutes` | oui ; expirée → 403 sur MinIO réel |
| Miniatures WebP 200/600/1200 | `test_generates_three_webp_variants`, `test_small_images_are_not_upscaled` | oui |
| Aucune donnée EXIF | `test_exif_and_gps_are_removed_from_every_produced_file` ; vérifié en plus par QA sur JPEG/PNG/WebP avec EXIF+GPS, ICC, XMP, commentaire | oui |
| Idempotence du worker | `test_worker_is_idempotent`, `test_rerun_after_partial_failure_completes_without_duplicates` | partiel : redélivrance **séquentielle** seulement ; **concurrente non couverte (B1)** |
| Propriétaire seul, 404 tiers | `test_complete_of_someone_elses_media_is_404` + GET | oui |
| Quota 60/h, ouvert si Redis tombe | `test_is_rate_limited_per_user`, `test_quota_is_skipped_when_redis_is_down` | oui |
| Événement outbox `media.uploaded` | `test_complete_registers_the_media_and_queues_processing` | oui (un seul événement attendu : violé en concurrence, M2) |
| Machine d'états | `test_state_machine.py` | oui, mais la transition est calculée sur un objet périmé (B1, M2) |

### 3 bis. Vérifications QA complémentaires (hors suite des développeurs)
MinIO réel, mêmes politique et commandes que le compose :
- POST présigné : dépôt valide 204 ; 5 Mo + 1 → 400 ; 0 octet → 400 ; `Content-Type` modifié, `key` modifiée, champ supplémentaire (`success_action_redirect`, `x-amz-meta-*`), écriture dans `media/` avec la politique d'`uploads/` → 403 ; politique expirée → 403.
- Lecture anonyme : `media/...` 200 ; `uploads/...` 403 ; liste du bucket sans préfixe 403 ; **liste avec `prefix=media` : 200 et énumère toutes les miniatures (m1)**.
- Images piégées via le worker (moto) : PNG 60000×3 px valide accepté ; PNG 6000×6000 (36 Mpx) accepté en 1,4 s ; dimensions mensongères refusées proprement ; WebP animé de 40 images 1500×1500 traité en 0,2 s (première image seule) ; JPEG + charge `<script>`/ZIP en queue : supprimée ; fichier remplacé par un PDF après `complete` (re-POST dans la fenêtre de 10 min) : refusé par le worker (`invalid_image`) : pas de contournement du contrôle.

## 4. Problèmes
### [BLOQUANT] B1 – Un média `ready` peut repasser `failed` en cas de traitement concurrent (redélivrance)
- **Où :** `backend/apps/listings/services.py` : `process_media` (l.~104-128) et `_fail` (l.~62-68).
- **Observé :** `process_media` charge le média (`status=UPLOADED`) sans verrou ; si un second worker (redélivrance Celery, ou second événement, voir M2) termine entre-temps (READY, original supprimé), le premier ne retrouve plus l'original (`ObjectNotFoundError`) et appelle `_fail`, qui fait `transition_to(FAILED)` sur l'objet périmé (`status` encore `uploaded` en mémoire) puis `save`. Résultat vérifié : `status = failed`, `failure_reason = upload_missing`, alors que les trois miniatures existent et que l'original n'existe plus ; `failed` est final, aucune reprise possible.
- **Attendu :** idempotence du worker sous redélivrance (exigence de la tâche) : un média déjà `ready` n'est jamais rétrogradé. `_fail` doit verrouiller la ligne (`select_for_update`), revérifier l'état (`UPLOADED`/`PENDING`) et ne rien faire sinon.
- **Reproduire :** test exploratoire (non commité, fichier `test_qa021_tmp.py`) : média `uploaded`, `monkeypatch` de `S3ObjectStorage.get` pour exécuter `services.process_media` (worker A) avant la lecture du worker B ; `services.process_media(pk)` ; `media.refresh_from_db()` -> `failed` au lieu de `ready`. Test à ajouter par le développeur : ce scénario, plus un double `complete` concurrent.

### [MAJEUR] M1 – Une erreur transitoire du stockage laisse le média bloqué en `uploaded`, sans reprise
- **Où :** `backend/apps/listings/tasks.py:10-12` (`autoretry_for=(OSError, ConnectionError)`).
- **Observé :** boto3 lève `EndpointConnectionError` et `ClientError` (5xx, `SlowDown`, 503), qui ne dérivent ni de `OSError` ni de `ConnectionError` (vérifié : seuls `ReadTimeoutError` et `ConnectTimeoutError` sont couverts). Après les 3 tentatives internes de boto, la tâche échoue sans réessai ; le média reste `uploaded`, et un nouvel appel à `complete` renvoie l'état sans relancer d'événement : aucun chemin de reprise.
- **Attendu :** réessais sur `botocore.exceptions.BotoCoreError` et `ClientError` non définitives (hors 403/404) avec backoff, ou balayage périodique des médias `uploaded` anciens (à rapprocher de la tâche de purge déjà citée en dette).
- **Reproduire :** `issubclass(botocore.exceptions.EndpointConnectionError, (OSError, ConnectionError))` -> `False`.

### [MAJEUR] M2 – `complete` n'est pas idempotent en concurrence : deux événements `media.uploaded`
- **Où :** `backend/apps/listings/services.py` : `complete_upload` (l.~71-95).
- **Observé :** lecture du média sans verrou ; deux requêtes simultanées lisent `pending`, passent toutes deux la transition (sur objet périmé) et publient chacune un événement (2 lignes outbox constatées), d'où deux workers en parallèle (déclencheur de B1). Un double-clic ou une relance réseau du client suffit.
- **Attendu :** `select_for_update` dans la transaction (ou `UPDATE ... WHERE status='pending'` conditionnel) : un seul événement.
- **Reproduire :** deux appels à `complete_upload` avec `selectors.get_media_of` renvoyant deux instances lues avant la première transition ; `OutboxEvent.objects.filter(event_type="media.uploaded").count()` -> 2.

### [MAJEUR] M3 – TDD partiellement non respecté et handoff inexact
- **Où :** commit 9542570 (modifie `test_complete_api`, `test_storage`, `test_upload_url_api`, `test_worker`) ; handoff §2 (« écrit avant le code »), §3.
- **Observé :** neuf tests ajoutés dans le commit feat, avec le code : parcours bout en bout, endpoint public distinct, quota si Redis tombe, objet disparu, objet trop gros au traitement, GIF, palette, type déclaré ≠ réel à `complete`, `get_head` d'un objet absent. Plusieurs couvrent des règles de sécurité annoncées. La preuve ROUGE est une erreur d'import de collecte. Le reste des modifications de tests dans ce commit est du reformatage.
- **Attendu :** chaque comportement a son test commité avant le code (ou, a minima, une mention honnête dans le handoff des tests ajoutés après coup).
- **Reproduire :** `git show 9542570 -- backend/apps/listings/tests`. Classé MAJEUR (et non BLOQUANT) car les comportements centraux et chaque critère d'acceptation ont leur test dans 9adf397.

### [MAJEUR] M4 – Les médias d'un compte anonymisé restent publics (RGPD)
- **Où :** `Media.owner` en `PROTECT` (`models.py`) ; `accounts.services.anonymize_account` (BE-015) ne traite pas les médias.
- **Observé :** après suppression du compte, les miniatures (visages possibles, objets du commerce) restent lisibles publiquement sous `media/<id>/...`.
- **Attendu :** décision et tâche de suivi : l'anonymisation du compte supprime (ou met en file de suppression) les objets du stockage et marque les médias supprimés. À traiter avant la mise en production, avec BE-022/BE-024 qui rattacheront les médias.

## Mineurs
- **m1** `backend/compose.yaml` (minio-init) : `mc anonymous set download .../media` autorise `ListBucket` avec `prefix=media` : un anonyme énumère tous les médias (vérifié) ; la ressource `media*` couvre aussi tout futur préfixe `media-...`. Utiliser un préfixe public plus spécifique, éviter le listing (bucket policy explicite `GetObject` seule) ; documenter la même règle pour le vrai S3/CDN.
- **m2** `compose.yaml` : images en `latest-dev` sans digest ; `api` et `worker` dépendent de `minio-init` : si le registre Chainguard est indisponible, toute la pile de dev (même hors médias) ne démarre pas. Ports 9000/9001 publiés sur toutes les interfaces avec des identifiants connus (comme db/redis existants) : lier à 127.0.0.1.
- **m3** `imaging.py` : les deux `info = {}` (défense en profondeur contre la fuite de métadonnées) ne sont couverts par aucun test (mutation survivante). Ajouter un test avec ICC + XMP + EXIF en PNG/WebP/JPEG (cas vérifié par QA, voir §3 bis).
- **m4** `prod.py` : la clé secrète de dev (`S3_SECRET_ACCESS_KEY` « dev-only* ») n'est pas refusée (seul l'identifiant l'est) ; `S3_ADDRESSING_STYLE` non validé.
- **m5** `process_media` : si la suppression de l'original échoue après le passage en `ready`, plus aucune reprise (statut final), l'original avec GPS reste dans `uploads/` jusqu'à la règle de cycle de vie du bucket (déjà citée en dette : à rendre obligatoire, pas optionnelle).
- **m6** Pic mémoire du worker : une image de 36 à 40 Mpx décode en plusieurs centaines de Mo ; fixer la concurrence du worker média ou baisser `MEDIA_MAX_PIXELS` (ex. 25 Mpx suffisent pour le cas d'usage photo mobile).
- **m7** `test_qr_hardening::test_signature_vectors_are_frozen_with_the_test_key` échoue hors compose (dépend de `SHOP_QR_SIGNING_KEY`) : fixer la clé dans le test (hors périmètre BE-021).

## 5. Tâches de suivi proposées
- **BE-021-a (correctif, avant fusion)** : B1, M2 (verrou de ligne + test de concurrence), M1 (reprise sur erreurs boto), compléter le handoff sur les tests ajoutés après le code (M3), m3, m4.
- Suivi RGPD des médias à la suppression de compte (M4), à rattacher à BE-015/BE-022.
- Tâche périodique de purge des médias `pending`/`uploaded` anciens et des originaux orphelins (m5).
- Durcissement du compose MinIO (m1, m2) ; politique publique/CDN de production à écrire dans le runbook.

## 6. Hypothèses du handoff : avis QA
Acceptables sans décision : 1 (étape `complete`, nécessaire), 2 (POST présigné, vérifié), 4, 8.
**À faire valider par l'utilisateur :**
- **H3** : JPEG/PNG/WebP seulement ; HEIC/HEIF (iPhone) refusé, à confirmer selon le parc d'appareils visé (conversion côté client ?).
- **H5** : suppression de l'original (retraitement impossible ; un changement de tailles ou de qualité nécessitera un nouvel envoi).
- **H6** : ICC supprimé (couleurs ternes pour les photos Display-P3 des iPhone récents).
- **H7** : tout compte authentifié peut envoyer des médias (pas seulement les professionnels) ; interaction avec la suppression RGPD (M4).
- **H9** : miniatures publiques sans authentification ni URL signée : acceptable pour des annonces, à reconsidérer pour tout média privé futur (messagerie, avis avec photo).
- Images Chainguard et licence AGPL de MinIO (dev seulement), et choix du fournisseur S3 de production (aucune politique de bucket testée en vrai S3).
- Plus : les spécifications `docs/specs/` manquent toujours (F-11, F-21, séquence 3.2) : la conformité n'a pu être vérifiée que contre le bloc de tâche.
