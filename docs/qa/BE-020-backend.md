# Rapport QA BE-020 – backend

**Date :** 2026-12-21
**Commit examiné :** ccb9479 (branche feat/BE-020-vitrine-professionnelle, au-dessus de main c936645)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 7

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Création, validation, droits, états, activation conditionnelle, photos (tout le périmètre) | 164f117 | ccb9479 | oui |

Preuve d'échec initiale présente et cohérente : oui. Sur 164f117 (checkout vérifié, retour sur la branche ensuite), `pytest apps/shops -x` donne `ImportError: cannot import name 'Shop'` à la collecte, comme dans le handoff. Le rouge est une erreur de collecte, pas un échec d'assertion, et il couvre tout le module d'un coup.

Un seul cycle test/feat est acceptable ici. Le commit de tests est complet (687 lignes, 3 fichiers de tests) et ne contient aucun code de production. Entre les deux commits, les tests ont seulement changé sur trois points :
- Reformatage ruff.
- Compteur de requêtes corrigé de 4 à 3. Le chiffre de 4 était bien une prévision fausse : le test de non-N+1 reste strict, avec 3 requêtes constantes.
- Renforcement de `test_status_and_owner_cannot_be_set_at_creation` (ajout de `Shop.objects.count() == 0`).

Aucune assertion n'a été affaiblie, et il n'y a ni skip ni xfail. Le commit de tests n'était pas formaté (MINEUR 7).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests | `make check` (conteneur api) | 880 passed |
| Couverture shops | `make test ARGS="apps/shops --cov=apps/shops --cov-report=term-missing"` | 98 % (views 100 %, services 99 %, models 97 %, validators 97 %, serializers 97 %) |
| Lint / format | ruff check, ruff format --check | OK |
| Typage | mypy . | OK (247 fichiers). `LOCAL=1` échoue sur cette machine car GDAL est absent : problème d'environnement, pas du code |
| Sécurité | bandit -r apps config | aucune alerte |
| Audit des dépendances | pip-audit | non exécuté (absent du conteneur) |
| Migrations | makemigrations --check | No changes detected. 0001 = CreateModel uniquement (sans RunPython), donc réversible |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn`, puis `git status` | schéma régénéré sans différence, avec `--fail-on-warn` |
| Schemathesis | non exécuté (API non lancée sur le port attendu) | hors périmètre de cette revue |

## 3. Couverture des critères d'acceptation
| Critère / test exigé | Test qui le couvre | OK |
|---------|--------------------|----|
| Création | test_api::test_create_shop, test_create_minimal_shop, test_state_machine::test_create_starts_registered_... | oui |
| Passage Actif conditionnel (nom, métier, quartier, photo) | test_activation_succeeds_when_complete, test_activation_refused_when_a_required_item_is_missing[4 cas], test_activation_reports_all_missing_items, test_api::test_activate_flow | oui |
| Retour suspended → active conditionnel | test_allowed_transition_to_active_applies_when_complete[suspended] (cas complet seulement) | partiel, voir MAJEUR 1 |
| Transitions interdites refusées | test_forbidden_transitions_are_refused (25 couples moins les 8 autorisés), test_registered_cannot_jump_to_active_even_when_complete, test_activate_from_registered_is_a_conflict | oui |
| Modification par un autre utilisateur → 403 | test_patch_by_another_user_is_403, ..._another_professional_even_active_is_403, photos et activation en 403, anonyme en 401 | oui |
| Impossible de retirer nom, métier, quartier ou dernière photo d'une vitrine active | test_active_shop_cannot_blank_required_fields, test_cannot_remove_last_photo_of_active_shop, test_api::test_patch_cannot_blank_name_of_active_shop, test_remove_last_photo_of_active_shop_refused | oui |
| Mass assignment (status, owner, id, activated_at) | test_patch_refuses_read_only_fields, test_status_and_owner_cannot_be_set_at_creation | oui |
| Vitrine publique sans donnée du propriétaire, non active masquée | test_active_shop_is_public_without_owner_data, test_non_active_shop_is_hidden_from_others | oui |
| Pas de N+1 | test_get_does_not_do_n_plus_one (3 requêtes) | oui |

Mutation mentale : si on supprime le contrôle de complétude pour `suspended → active`, aucun test n'échoue (MAJEUR 1). Si on casse les autres règles (droits du propriétaire, matrice de transitions, complétude depuis `phone_verified`, blocage de la dernière photo), un test échoue. `mutmut` n'a pas été lancé.

## 4. Vérifications exécutées (tests exploratoires jetables, supprimés)
- **Voie d'écriture du statut.**
  - `Shop.transition_to` est le seul endroit qui écrit `status` en production (grep). Il n'y a pas d'`admin.py`.
  - Le serializer d'écriture n'a pas de champ `status` et rejette les clés inconnues en 400.
  - Les services `suspend_shop` et `reinstate_shop` passent aussi par `transition_to`.
  - Les tests utilisent `.update(status=...)` pour préparer l'état : c'est acceptable côté test uniquement.
- **Concurrence.** Six activations simultanées de la même vitrine (`transactional_db`, threads) donnent 1 succès, 5 `invalid_transition` et 1 seul événement `shop.status_changed` vers `active`. Le `select_for_update` fonctionne. Cette vérification n'est pas dans la suite de tests (MINEUR 6).
- **Outbox.** Les payloads sont `{shop_id}` et `{shop_id, from, to}` : aucune donnée personnelle. Les événements sont publiés dans la même transaction.
- **Retour depuis suspended.** Après suspension puis retrait de la photo (autorisé), `reinstate_shop` lève bien `ShopIncompleteError`. Le comportement est correct, mais il n'est pas testé.
- **Clés de photo.**
  - Refusées : `.a.jpg`, `//`, `%0a`, majuscules (`SHOPS/`, `.JPG`), accents, URL, `..` en traversée, préfixe d'une autre vitrine.
  - Acceptées : `shops/0<id>/a.jpg` et `a..jpg` (MINEUR 1).
  - Un `\n` final est supprimé par le trim de DRF avant le contrôle : pas de contournement.
- **Droits.** Un non-propriétaire reçoit 403 sur PATCH, activate, photos (POST) et photos (DELETE, même pour une photo inexistante). L'anonyme reçoit 401. Une vitrine inconnue donne 404.
- **Entrées.**
  - Sont refusés : `lat` booléen, trades imbriqués, téléphone de 40 caractères, coordonnées hors Guinée, chevauchement d'horaires, plus de 3 plages par jour.
  - Sont acceptés : `opening_hours: {"mon": []}` (fermé), `location: null` (efface), nom avec accents, emoji et HTML. Le HTML est stocké tel quel et exposé en JSON : l'échappement revient au frontend.
- **Lien WhatsApp.** Il est construit côté serveur depuis un numéro normalisé. Aucune URL n'est acceptée.
- **PROTECT sur `owner`.** Confirmé dans `models.py:44`. Voir aussi MAJEUR 2.

## 5. Problèmes

### [MAJEUR 1] Le retour `suspended → active` est testé uniquement dans le cas complet, et le payload `shop.status_changed` n'est pas assertionné
- **Où :** `backend/apps/shops/tests/test_state_machine.py:182-190` ; règle dans `backend/apps/shops/models.py:94-98`.
- **Observé :** `test_activation_refused_when_a_required_item_is_missing` part toujours de `phone_verified`. `test_allowed_transition_to_active_applies_when_complete` ne couvre que le cas complet. `test_activation_succeeds_when_complete` ne vérifie que l'existence d'un événement `shop.status_changed`, pas son contenu. J'ai vérifié par un test jetable que le code est correct, mais sans test, un retrait du contrôle de complétude à la réactivation passerait inaperçu.
- **Attendu :** un test `suspended` + élément manquant (par exemple, photo retirée pendant la suspension) qui attend `ShopIncompleteError` et un statut inchangé ; une assertion sur le payload `{shop_id, from, to}` et sur l'absence de donnée personnelle.
- **Gravité :** MAJEUR (le code est juste, le filet de tests est incomplet sur une règle explicitement demandée).

### [MAJEUR 2] Une vitrine reste publique après l'anonymisation du compte du propriétaire
- **Où :** `backend/apps/shops/api/views.py:122-128` (visibilité) ; consommateur de `account.anonymized` absent (handoff §9, point 4).
- **Observé :** après `anonymize_account(owner)`, `GET /api/v1/shops/<id>/` renvoie 200 avec `phone`, `name` et `location` inchangés. Test jetable : `PUBLIC AFTER ANON 200 +224622123456 Atelier Mariama {'lat': 9.5092, 'lng': -13.7122}`.
- **Attendu :** à la suppression du compte (BE-015, déjà fusionnée), la vitrine passe à `closed` et ses coordonnées personnelles (téléphone, WhatsApp, position) sont effacées. Les données comptables éventuelles sont conservées séparément.
- **Pourquoi pas BLOQUANT :** le critère de BE-020 ne l'exige pas, l'écart est identifié et documenté dans le handoff, et aucune donnée n'est encore en production.
- **Suivi :** tâche obligatoire avant la mise en production et avant d'exposer la vitrine dans le frontend. Elle doit aussi couvrir le désactivation de la vitrine dans les listes publiques futures.

### [MAJEUR 3] Le critère « au moins une photo » est satisfait par une clé fictive
- **Où :** `backend/apps/shops/services.py:151-165`, `backend/apps/shops/validators.py:17-19`.
- **Observé :** `add_photo` n'enregistre qu'une clé d'objet `shops/<id>/<fichier>.<ext>`. Un propriétaire peut donc activer sa vitrine avec une photo inexistante. Le handoff le signale (module média à venir).
- **Attendu :** vérification de l'existence et du type de l'objet dans le stockage avant d'accepter la clé, dans la tâche média.
- **Pourquoi pas BLOQUANT :** le périmètre de la tâche exclut le téléversement, la limitation est transparente, et la règle de complétude est bien appliquée au niveau des données.
- **Suivi :** la tâche média doit imposer cette vérification, avec un test qui échoue si la clé n'existe pas. Cette tâche doit aussi réévaluer les vitrines déjà actives qui ont une photo fantôme.

### [MINEUR 1] Clé de photo non canonique
- **Où :** `backend/apps/shops/validators.py:17-19` et `backend/apps/shops/api/serializers.py:133`.
- **Observé :** `shops/0<id>/a.jpg` (zéro en tête) et `a..jpg` sont acceptés, parce que le préfixe est comparé via `int()`. Il n'y a pas de franchissement de vitrine, mais deux écritures désignent la même vitrine et le futur module média pourrait comparer des chaînes.
- **Attendu :** préfixe comparé en chaîne (`f"shops/{shop_id}/"`) ; refuser `..` dans le nom de fichier.

### [MINEUR 2] Un corps invalide d'un non-propriétaire donne 400 avant 403
- **Où :** `backend/apps/shops/api/views.py:152-153` (`_body` avant `update_shop`).
- **Observé :** PATCH d'un tiers avec `{"name": ""}` renvoie 400 au lieu de 403. Ce n'est pas une fuite grave (les ids sont séquentiels et l'existence est déjà révélée par le 403).
- **Attendu :** contrôler la propriété avant de valider le corps.

### [MINEUR 3] Aucun déclencheur pour `registered → phone_verified` après la création
- **Où :** `backend/apps/shops/services.py:67-70`.
- **Observé :** le passage n'a lieu qu'à la création. Si le numéro est vérifié plus tard, la vitrine reste `registered`, et `activate` renvoie un 409 sans issue pour l'utilisateur. En pratique la connexion se fait par OTP, donc le numéro est déjà vérifié : le risque est faible.
- **Attendu :** un service ou un handler d'événement qui pousse la vitrine à `phone_verified` après la vérification, ou une décision produit explicite.

### [MINEUR 4] Retrait de photo autorisé sur une vitrine fermée
- **Où :** `backend/apps/shops/services.py:168-179`.
- **Observé :** `add_photo` et `update_shop` refusent les vitrines `closed`, pas `remove_photo`. Incohérence avec « fermée = non modifiable ».
- **Attendu :** même refus (409 `invalid_transition`) pour `remove_photo`.

### [MINEUR 5] Machine d'états : `suspended` et `closed` sont une proposition non validée, sans endpoint
- **Où :** `backend/apps/shops/models.py:36-42`.
- **Observé :** la table est cohérente : `closed` est terminal, `suspended` revient à `active` sous condition de complétude, le texte de la tâche (`registered → phone_verified → active`) est respecté, et le test des 25 couples garde la matrice. Risques : aucun endpoint ni service de fermeture (la fermeture n'est atteignable que via une future réaction à `account.anonymized`) ; `suspended` ne laisse aucune trace de motif ni de date ; le propriétaire d'une vitrine suspendue peut encore la modifier et retirer ses photos.
- **Attendu :** valider les états avec le produit ; si `suspended` est conservé, bloquer la modification par le propriétaire ou la limiter.

### [MINEUR 6] Pas de test de concurrence versionné
- **Où :** `backend/apps/shops/tests/`.
- **Observé :** le verrou `select_for_update` fonctionne (vérifié ci-dessus) mais rien ne le protège contre une régression.
- **Attendu :** un test `transaction=True` avec threads pour la double activation.

### [MINEUR 7] Hygiène du commit de tests et du handoff
- **Où :** commit 164f117 ; `docs/handoffs/BE-020.md:3`.
- **Observé :**
  - Le commit de tests n'était pas formaté (`ruff format`).
  - Le rouge initial est une `ImportError` de collecte, pas un échec d'assertion.
  - Erreur factuelle du handoff : « BE-015 non fusionné ou fusionné ». BE-015 est déjà fusionné (c936645, PR #15).
  - Autre inexactitude : le handoff écrit « un test créait deux comptes avec le même numéro (erreur de test, corrigée) », ce que le diff 164f117..ccb9479 ne montre pas. Le diff ne contient que du formatage, le compteur 4 → 3 et le renforcement de `test_status_and_owner_cannot_be_set_at_creation`. Il n'y a aucune trace de cette correction dans les commits.
- **Attendu :** commit de tests formaté ; handoff corrigé.

## 6. Points ouverts du handoff
| # | Point | Appréciation |
|---|-------|--------------|
| 1 | États `suspended` et `closed` à valider | Acceptable pour cette tâche (non rejeté pour ce seul motif). Voir MINEUR 5. |
| 2 | Passage `client` → `pro` | Acceptable : hors périmètre de BE-020. |
| 3 | Module média | Acceptable avec MAJEUR 3 en suivi obligatoire. |
| 4 | Réaction à `account.anonymized` | Non bloquant ici, mais MAJEUR 2 en suivi prioritaire. |
| 5 | Téléphone fixe refusé | Acceptable (règle héritée de l'authentification). |
| 6 | `Co-Authored-By` | Conforme à la consigne d'attribution de la session. |

## 7. Tâches de suivi proposées
1. (MAJEUR 2) BE-xxx : consommateur de `account.anonymized` : clôture de la vitrine et effacement du téléphone, du WhatsApp et de la position, avec tests de bout en bout.
2. (MAJEUR 3) Module média : URL pré-signées, vérification de l'existence et du type de l'objet à l'ajout de la photo ; réévaluation des vitrines déjà actives.
3. (MAJEUR 1) Ajouter les tests manquants sur le retour depuis `suspended` incomplet et sur le payload des événements.
4. (MINEUR 1 à 4, 6) Durcir la comparaison du préfixe de clé, l'ordre propriété avant validation, un déclencheur `registered → phone_verified`, `remove_photo` sur vitrine fermée, un test de concurrence.
5. (MINEUR 5) Faire valider `suspended` et `closed` par le produit et définir leurs endpoints et droits.
6. Exécuter `pip-audit` et `schemathesis` dans la CI (non exécutables sur ce poste).
