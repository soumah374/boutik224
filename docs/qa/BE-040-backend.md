# Rapport QA BE-040 – backend

**Date :** 2026-12-28
**Commit examiné :** 97ab2d8 (base 57e1611)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Programme, versions, cartes, suppression de compte | bbf0caf | ed59b3e | oui |
| Transitions, absence d'interblocage à la suppression du propriétaire | 6e1313b | ed59b3e | oui |
| Consommateur RGPD enregistré au démarrage | a8f709b | ed59b3e | non (voir MINEUR 4) |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur une copie de bbf0caf : 55 échecs dans `apps/loyalty` (routes absentes, services absents), comme annoncé. Le second rouge (interblocage) est confirmé par la mutation de l'ordre des verrous, que `test_concurrency.py` détecte. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 040 --cov` | 4658 passés, 2 ignorés, 1 échec connu (`test_the_event_erases_what_an_older_version_left`, ordre des tests) ; couverture 99 % (`loyalty/models.py` 95 %, `loyalty/services.py` 97 %) |
| Lint / format | `checks.sh 040` | OK |
| Typage | mypy | OK, 417 fichiers |
| Sécurité (bandit, audits) | bandit | OK ; pip-audit non exécuté (aucune dépendance modifiée) |
| Migrations | `makemigrations --check`, `migrate loyalty zero` puis `migrate loyalty` | OK, réversible |
| Contrat OpenAPI / schemathesis | `spectacular --validate --fail-on-warn` puis diff | identique ; ajouts seuls, `KindEnum` inchangé ; schemathesis non exécuté (API non lancée) |
| `core/tests/test_celery_log_redaction.py` | seul, puis après `apps/loyalty` | 4 passés ; 63 passés. `apps/core apps/listings apps/loyalty apps/shops` : 3819 passés, 2 ignorés ; base 57e1611 sans `loyalty` : 3759 passés, 2 ignorés. Les deux échecs annoncés au handoff ne se reproduisent pas |
| Bundle / Lighthouse / Playwright | | sans objet (backend) |

Requêtes mesurées : GET 2 (encore 2 avec 33 versions), PATCH 7, DELETE 6, POST 8. Pas de liste, pas de N+1. Aucun événement publié. Empreinte absente des réponses et des journaux sur le parcours création, carte, modification, lecture, suppression.

Mutations manuelles (copie dans le conteneur, 31) : 29 détectées, 2 survivantes (MAJEUR 1 et 2). `mutmut` non lancé.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Programme créé et visible sur la vitrine | `test_owner_creates_a_stamp_program_visible_on_the_shop`, `test_owner_creates_a_points_program` | oui |
| Objectif >= 2 et bornes hautes | `test_invalid_terms_are_refused`, `test_stamp_goal_bounds_are_accepted` | oui |
| Un seul programme actif | `test_second_active_program_is_refused`, `test_database_refuses_a_second_active_program`, `test_simultaneous_creations_leave_a_single_active_program` | oui |
| Changement d'objectif pour les nouvelles cartes seulement | `test_goal_change_applies_to_new_cards_only` | oui (vitrine : MAJEUR 1) |

Vérifié en plus, par tests exploratoires :
- Entrées : booléen, décimal, liste, `null`, entier géant, chaîne de 5000 chiffres, NUL, substitut Unicode, corps non objet ou illisible, `NaN`, `1e999` : 400 ; `PUT` : 405. Numéros masqués (indicatif, découpage inhabituel, virgules, caractères de contrôle intercalés).
- Concurrence : ouverture pendant une modification ou un arrêt, et l'inverse ; création pendant un arrêt (un seul actif) ; création et modification pendant la suppression du propriétaire (refusées, `account_unavailable`).
- Accès croisé, vitrine cachée ou suspendue : couverts par les tests du développeur sur les quatre méthodes, mutations détectées.
- Frontières : `loyalty` n'importe que `core`, `accounts.User` et le service `shops`.

## 4. Problèmes
### [MAJEUR] 1. Rien ne vérifie que la vitrine publie les nouvelles conditions après une modification
- **Où :** `backend/apps/loyalty/selectors.py:15` ; `backend/apps/loyalty/tests/test_program_api.py` (`test_change_creates_a_new_version_and_keeps_the_old_one`).
- **Observé :** en remplaçant `order_by("-number")` par `order_by("number")` dans `active_terms`, les 60 tests passent alors que la vitrine affiche pour toujours la première version. Les tests de modification ne lisent que la réponse du PATCH et la base. Le code livré est correct.
- **Attendu :** un test qui fait un GET public après le PATCH.
- **Reproduire :** appliquer la mutation, puis `pytest apps/loyalty` (vert) ; un test `PATCH goal=8` suivi de `GET` échoue.

### [MAJEUR] 2. Le verrou du compte dans les écritures du programme n'est protégé par aucun test
- **Où :** `backend/apps/loyalty/services.py`, `_lock_managed_shop` (`select_for_update` sur `User`).
- **Observé :** sans ce `select_for_update`, les 60 tests passent. Une création lancée pendant la suppression du propriétaire réussit alors et laisse un programme actif, avec son texte de récompense, sur un compte anonymisé. Le code livré la refuse bien.
- **Attendu :** un test `transaction=True` : suppression en cours (pause après `erase_owner_shop`), `create_program` doit lever `AccountUnavailableError` et ne rien laisser.
- **Reproduire :** retirer `.select_for_update()`, rejouer ce scénario : `actifs=1, textes=['Une coupe offerte']`.

### [MINEUR] 1. Interblocage possible à la suppression d'un client qui a une carte par numéro
- **Où :** `backend/apps/loyalty/services.py`, `erase_client_cards` et `open_card` ; `backend/apps/accounts/services.py:767`.
- **Observé :** le client a une carte par empreinte dans la vitrine. Une ouverture par compte (non validée) puis la suppression du compte : la suppression tient la ligne `User` et attend l'index unique `(shop, client)`, l'ouverture attend la ligne `User` pour sa clé étrangère. PostgreSQL annule l'une des deux (`OperationalError: deadlock detected`, l'ouverture lors de l'essai). Aucune donnée corrompue.
- **Portée :** `open_card` n'a pas encore d'appelant ; il faut la double carte que BE-041 doit traiter. Le même cycle existe si le client est le propriétaire de la vitrine, cas écarté par `trust` (pas de transaction avec soi-même).
- **Attendu :** en BE-041, `open_card(client_id=...)` retrouve aussi la carte par `User.phone_hash` et la rattache, sous un verrou pris dans le même ordre que la suppression (compte, puis programme) ; test de concurrence.
- **Reproduire :** `open_card(shop, phone_hash=client.phone_hash)` ; dans un fil, `open_card(shop, client_id=client.pk)` dans une transaction gardée ouverte ; `anonymize_account(client)`.

### [MINEUR] 2. Une récompense faite de caractères de contrôle est acceptée et publiée
- **Où :** `backend/apps/core/public_text.py:31` (règle commune, antérieure), utilisée par `loyalty/services.py` `_clean_reward`.
- **Observé :** `reward="\u0001\u0002\u0007"` : 201, texte invisible publié ; `"Ok\u001b[31m rouge"` conserve le caractère d'échappement.
- **Attendu :** caractères de catégorie `Cc` retirés (hors blancs), récompense vide refusée.
- **Reproduire :** `POST /api/v1/shops/{id}/loyalty-program/` avec ce texte.

### [MINEUR] 3. Aucune limite sur les écritures du programme
- **Où :** `backend/apps/loyalty/api/views.py` (`post`, `patch`).
- **Observé :** chaque PATCH qui change une valeur ajoute une version, sans quota (30 modifications d'affilée acceptées).
- **Attendu :** un quota par compte (`core/rate_limit.py`).

### [MINEUR] 4. Test du consommateur RGPD ajusté après le code
- **Où :** commit a8f709b (`shops/tests/test_consumer_registration.py`, `loyalty/tests/test_account_deletion.py`).
- **Observé :** l'enregistrement du consommateur au démarrage est ajouté à la liste attendue après `feat`. La mutation (import retiré) est bien détectée.
- **Attendu :** l'attendu dans le commit rouge.

## 5. Tâches de suivi proposées
- BE-040-a : tests des MAJEUR 1 et 2.
- BE-041 : MINEUR 1 et double carte (dette déclarée) ; `open_card` ne regarde pas l'état de la vitrine (une vitrine suspendue ouvre des cartes) : à décider ; ouverture par empreinte concurrente à la suppression du compte non sérialisée.
- BE-042 : rattachement d'une carte d'un programme arrêté au nouveau programme (point « À valider » du handoff).
- Socle : MINEUR 2 ; restaurer le registre après `clear_handlers` dans les tests de `core`.
