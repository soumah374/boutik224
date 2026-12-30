# Rapport QA BE-021-d – backend

**Date :** 2026-12-30
**Commit examiné :** `d3c2132` (base `origin/main` `47d395c`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 4

Aucun cas de photo utilisée supprimée n'a été trouvé. Les 4 MAJEUR sont à traiter en suivi, de préférence
avant l'ouverture au public (le premier est une régression introduite par la tâche).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Nettoyage des médias inutilisés | `1c236b1` | `ace5db4` | oui |

Preuve d'échec initiale présente et cohérente : **non** au handoff (voir mineur 4). Rejoué par QA sur
`1c236b1` : échec à la collecte (`ImportError: cannot import name 'cleanup_services'`), donc aucun test
exécuté individuellement au rouge. `ace5db4` retouche le fichier de test (mise en forme, `freeze_time` sur le
test de famine), sans affaiblir d'assertion.

### Mutations (fichier `test_unused_media_cleanup.py`, sur une copie jetable)
| Mutation | Résultat |
|---|---|
| Sans `mark_used` (annonces) / (galerie) | tuée / tuée |
| Galerie sans verrou du média | tuée |
| Galerie absente de `media_in_use` | tuée |
| `purge_unused` sans `select_for_update` | tuée |
| `purge_unused` sans revérification de l'usage sous verrou | **survit** |
| `purge_unused` sans la garde `since > before` | **survit** |
| Échec sans mise à jour de `updated_at` | **survit** |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/listings apps/shops apps/accounts --cov` | 2 031 passés ; listings + shops 98 % ; `cleanup_services.py` 95 % (lignes 65-66 non couvertes). Suite complète non rejouée (développeur : 5 555 passés, 2 ignorés) |
| Lint / format | `ruff check`, `ruff format --check` | sans erreur |
| Typage | `mypy .` | sans erreur (489 fichiers) |
| Sécurité | `bandit -q -r apps config` | sans constat ; `pip-audit` non lancé (aucun service externe) |
| Migrations | `makemigrations --check`, `migrate listings 0006` puis `0007` | rien en attente ; réversible |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` + diff | identique ; client TypeScript régénéré identique. `schemathesis` non lancé |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Supprimé après le délai, miniatures et copie maîtresse comprises | `test_a_photo_removed_from_the_gallery...`, `..._from_a_listing...`, `test_a_photo_never_used...` | oui |
| Utilisé ou réutilisé : jamais supprimé | `..._in_any_state_is_kept`, `..._used_in_one_place_only...`, `test_a_reused_photo...`, `..._back_in_use_without_the_service...` | oui |
| Sous concurrence | `test_a_photo_being_reused_is_not_deleted`, `..._being_deleted_cannot_be_reused` | oui, avec MAJEUR 1 et 2 |
| Rejouable, isolé, décompte | `test_a_storage_failure_is_isolated...`, `test_failing_media_do_not_starve...`, `..._not_touched_again` | oui, avec mineur 2 |

### Vérifications complémentaires (essais QA temporaires, retirés)
- **Usages d'un média** : seuls `ListingPhoto.media_id` et `ShopRealization.media_id` désignent un média.
  `ShopPhoto.storage_key` est limité à `shops/<id>/<fichier>` (`PhotoCreateSerializer.validate_key`) et ne
  peut pas viser `media/` ; aucun usage par JSON, événement ou commande. Une annonce supprimée perd ses
  lignes, tous les autres états les gardent.
- **Concurrence, threads réels** : deux passages simultanés et purge RGPD (tous purgés, aucun objet restant) ;
  suppression de compte pendant un passage ; `process_media` et `regenerate_variants` interrompus par une
  suppression (aucun objet orphelin) ; 45 s de charge aléatoire (3 vitrines, 2 nettoyeurs, 658 rattachements,
  311 suppressions, 1 265 contrôles) : **jamais un média utilisé à l'état `deleted`**. Une
  `OperationalError` côté utilisateur sur cette charge (message non relevé).
- **Volume, 100 000 médias** (machine chargée) : mise à jour des dates 18 s au premier passage (801 requêtes),
  10 s ensuite (601) ; lot de 500 suppressions 21 s avec moto ; sélection des échus 0,5 s quand tout est échu.
- **Migration** : colonne nulle sans réécriture ; index partiel créé sans `CONCURRENTLY` (écritures de
  `listings_media` bloquées le temps d'un parcours de table, acceptable à la taille actuelle).
- **Rejeu galerie et codes d'erreur** : inchangés (tests `apps/shops` verts).
- **Journaux** : ni clé ni identifiant dans `media_cleanup` et `media_cleanup_failed`.
- **Déploiement** : ordre « API avant `beat` et worker » présent au handoff.

## 4. Problèmes

### [MAJEUR 1] Interblocages nouveaux entre rattachements et avec le nettoyage
- **Où :** `apps/shops/services.py:275` (verrou du média sous verrou `FOR UPDATE` de la vitrine) ;
  `apps/listings/cleanup_services.py:49-52` (`update` de plusieurs lignes sans ordre de verrouillage).
- **Observé :** `OperationalError: deadlock detected`, donc réponse 500 ; rien n'est perdu, la transaction est
  annulée.
  - a) Galerie contre création d'annonce avec la même photo : l'annonce tient le média puis, au commit, veut
    `KEY SHARE` sur la vitrine (clé étrangère différée) ; la galerie tient la vitrine et veut le média.
    Reproduit ; même résultat avec `publish_listing`. Avec `lock=False` dans la galerie (comportement de
    `main`), les deux requêtes aboutissent : la régression vient de cette tâche.
  - b) Nettoyage contre création d'annonce : le rattachement verrouille par identifiant croissant, le `UPDATE`
    du nettoyage dans l'ordre physique. Reproduit en forçant l'entrelacement : c'est la requête de
    l'utilisateur qui est annulée.
- **Attendu :** aucun cycle ; ordre des verrous identique partout.
- **Reproduire :** a) A = `create_listing(photos=[p])` mis en pause après `mark_used` ; B =
  `add_realization(p)` ; reprendre A. b) médias L<M<H insérés dans l'ordre H, M, L ; T0 verrouille M ;
  T1 = `create_listing([L, M, H])` ; T2 = `refresh_unused_dates()` ; T0 valide.
- **Piste :** verrou de vitrine en `FOR NO KEY UPDATE` (`no_key=True`) ; dans le nettoyage, verrouiller les
  lignes `order_by("pk")` avant le `update`.

### [MAJEUR 2] La revérification d'usage sous verrou n'est testée par rien
- **Où :** `apps/listings/cleanup_services.py:64-66`.
- **Observé :** remplacer `if media_in_use([media_id]):` par `if False:` laisse les 27 tests verts ; lignes
  65-66 non couvertes. Même constat pour la garde `since > before` (ligne 62). C'est le dernier rempart contre
  la suppression d'une photo utilisée. `test_a_photo_being_reused...` passe grâce à `mark_used` seul.
- **Attendu :** un test où `purge_unused` reçoit un média échu **et** utilisé (rattaché sans `mark_used`), et
  un autre avec une date plus récente que `before`.
- **Reproduire :** mutation ci-dessus, puis `pytest apps/listings/tests/test_unused_media_cleanup.py`.

### [MAJEUR 3] Le test gardien laisse passer un nouvel usage
- **Où :** `apps/listings/tests/test_unused_media_cleanup.py:296-307`.
- **Observé :** il compare des noms de modèles, et ne reconnaît qu'un champ dont le nom contient `media` ou
  une relation vers `Media`. Il reste vert avec `ShopRealization.before_media_id` (second usage sur un modèle
  déjà listé) et avec `ShopPhoto.cover = UUIDField()`. Dans les deux cas, la photo serait supprimée au bout de
  7 jours. Il détecte bien un `ManyToManyField` et un `logo_media_id` sur un nouveau modèle.
- **Attendu :** comparer des couples `(modèle, champ)` et signaler tout `UUIDField` non déclaré (liste
  explicite des UUID qui ne sont pas des médias).
- **Reproduire :** ajouter l'un des deux champs, puis `pytest ... -k every_model` : 1 passé.

### [MAJEUR 4] Passage sans budget de temps quand le stockage répond mal
- **Où :** `apps/listings/cleanup_services.py:81-88` ; `apps/listings/tasks.py:97`.
- **Observé (lecture du code, non exécuté) :** jusqu'à 500 médias en série, chacun pouvant attendre plusieurs
  dizaines de secondes (délais 3 s / 10 s, 3 essais), sans budget ni arrêt après des échecs successifs, et
  aucune limite de temps Celery. Une panne lente peut occuper un processus des heures, sur la file `default`
  partagée, avec un nouveau passage chaque heure ; avec `acks_late`, le délai d'acquittement de RabbitMQ
  (30 min par défaut) peut provoquer une redélivraison.
- **Attendu :** budget de temps comme `LISTING_LIFECYCLE_MAX_SECONDS`, ou arrêt après N échecs consécutifs.

### [MINEUR 1] Date d'inutilisation posée sur une photo utilisée
- **Où :** `apps/listings/cleanup_services.py:44-52`.
- **Observé :** un rattachement validé entre `media_in_use` et `update` (média jamais daté, donc `mark_used`
  sans effet) laisse `unused_since` sur une photo utilisée. Le passage suivant l'efface ; mais si la photo est
  retirée avant ce passage, le délai part de l'ancienne date. Reproduit avec dates figées, en simulant un arrêt de `beat` de 8 jours :
  la photo est supprimée au premier passage après son retrait. En fonctionnement normal, l'écart est d'une
  heure au plus. Aucune photo encore utilisée n'est supprimée.
- **Attendu :** verrouiller les lignes avant de constater l'usage.

### [MINEUR 2] Le test de famine ne protège pas la ligne qui l'empêche
- **Où :** `apps/listings/tests/test_unused_media_cleanup.py:184-199`, `cleanup_services.py:86`.
- **Observé :** au premier échec, `transition_to` a déjà avancé `updated_at` ; sans la ligne 86, le test reste
  vert. Un troisième passage est nécessaire pour la vérifier.

### [MINEUR 3] Retour arrière non décrit
- **Où :** `docs/handoffs/BE-021-d.md` §5.
- **Attendu :** « arrêter `beat` avant de revenir à une API antérieure » : elle ne prend pas le verrou de la
  galerie et n'efface pas `unused_since`.

### [MINEUR 4] Preuve du rouge absente du handoff
- **Où :** `docs/handoffs/BE-021-d.md`.
- **Attendu :** sortie de l'échec initial, comme dans les handoffs précédents.

## 5. Tâches de suivi proposées
- Correctif des interblocages (MAJEUR 1), avec tests à threads.
- Tests des gardes de `purge_unused`, gardien par champ, test de famine (MAJEUR 2 et 3, mineur 2).
- Budget de temps du nettoyage (MAJEUR 4), à joindre à BE-021-e.

## 6. Non vérifié
Suite complète, `pip-audit`, `schemathesis`, MinIO réel (moto seulement), worker, `beat` et RabbitMQ réels,
panne lente du stockage (MAJEUR 4), verrou de la migration sur une table volumineuse.

## 7. Validation finale (2026-12-30)
**VERDICT : APPROUVÉ** – commit examiné `f502955` (correctifs `552c4ac`, `2cf885c`, `226a635`, `main` intégré).
Reste : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR nouveau. Les 4 MAJEUR et 4 mineurs ci-dessus sont traités.

- **Interblocages** : les deux scénarios rejoués aboutissent (création, publication, et avec un troisième
  demandeur d'un verrou complet de la vitrine). Charge aléatoire de 45 s : 1 397 rattachements, 659
  suppressions, 42 passages, 1 817 contrôles, **aucune `OperationalError`** et aucun média utilisé supprimé.
- **Mutations**, toutes tuées : revérification d'usage, garde `since`, `updated_at`, `no_key`, `skip_locked`,
  budget, `Shop.cover`, `ShopRealization.before_media_id`.
- **Contrôles** : `test_unused_media_cleanup.py` 33 passés ; `ruff`, `mypy` (491 fichiers), migrations et
  schéma OpenAPI sans écart.
- **[MINEUR] Budget entamé par la mise à jour des dates** (`cleanup_services.py`, `cleanup_unused_media`) :
  l'échéance est prise avant `refresh_unused_dates`. Si celle-ci dépasse `MEDIA_CLEANUP_MAX_SECONDS`, aucun
  passage ne supprime rien. Loin du seuil par défaut (10 à 18 s pour 100 000 médias, 600 s), atteignable si le
  réglage est au minimum (10 s). Attendu : échéance prise après les dates, ou au moins une suppression par
  passage. Constat de lecture, non exécuté.
- **Non vérifié** : suite complète (lancée par le développeur, résultat non reçu : à confirmer verte avant
  fusion), couverture, et les points du §6.
