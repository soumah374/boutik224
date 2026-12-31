# Rapport QA BE-062 – backend

**Date :** 2026-12-31
**Commit examiné :** 03b6be1 (`feat/BE-062-referentiels`, diff `origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Les deux MAJEUR touchent au même sujet que la décision du 2026-12-31 (un temps de boost payé qui
court sans effet) par des chemins qu'elle ne nomme pas. Ils demandent une décision de l'utilisateur.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| API : droits, écritures, trace, cache | 28e61b8 | b587292 | oui |
| Suppression d'un élément utilisé | 8dae456 | a928f3e | oui |
| Référentiel désactivé gardé (vitrine, annonce) | 9a1a708 | 06e495b | oui |
| Rechargement et admin Django | 6516b82 | becabfe | oui |
| Garde des boosts | 50e05fe | 3e2af97 | oui |

`46e9eb9` ajoute deux tests après coup (code inconnu, refus au niveau du service).

Preuve d'échec initiale présente et cohérente : oui (handoff §3, non rejouée).

Tests retirés ou modifiés, relus : rien d'affaibli. `a_boost_in_a_deactivated_commune_no_longer_leads...`
décrit une situation désormais refusée (409) ; `orders_and_tariffs_of_a_deactivated_commune_stay`
désactive après la fin du boost, le cas « avec commande en cours » étant couvert par la garde. Les
deux autres retouches ajoutent un cas et une annotation de type. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
Conteneurs `qa062-*`, base jetable, copies du worktree ; pile compose partagée non touchée.

| Vérification | Résultat |
|--------------|----------|
| `pytest --cov --cov-fail-under=90` | 6568 passed, 2 skipped, couverture 98,66 % (30 min 33 s) |
| `ruff check`, `ruff format --check` | sans erreur (595 fichiers) |
| `mypy .` | sans erreur (595 fichiers) |
| `bandit` | code retour 0 (avertissements `nosec` préexistants) |
| `pip-audit` (export `uv`, sans la liste d'exceptions) | 1 alerte hors tâche : pillow 13.0.0, CVE-2026-137940 (§5) |
| `makemigrations --check` | aucun changement |
| Migrations `referentials.0003`, `backoffice.0003` | annulées puis réappliquées ; deux tables nouvelles, compatibles avec l'ancien code |
| Schéma OpenAPI régénéré (`--validate --fail-on-warn`) | identique ; 17 chemins et 21 schémas ajoutés, aucun retiré ni modifié |
| Client TypeScript régénéré | identique |
| Front `lint`, `typecheck` (Node 22) | sans erreur |
| Front vitest (2 processus, charge machine ~23) | 1477 passed, 11 failed sur 1488 ; fichiers en échec relancés seuls : 8 échecs ; puis, attente `findBy` portée à 20 s dans la copie : 156/156 sur les 7 derniers fichiers |
| Couverture du front | **non relevée** (vitest ne la publie pas quand un test échoue) |
| Playwright, schemathesis, Lighthouse | non lancés |

Le seul changement du front est `schema.d.ts` (types, sans code exécuté) : ces échecs sont des délais
dépassés sous charge, sans lien avec la tâche.

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---------|------|----|
| Seul un admin modifie | `test_only_an_administrator_reads_or_writes` | oui |
| Un élément utilisé ne se supprime pas | `test_referential_deletion.py` | oui |
| Désactivation | `test_referential_deactivation.py` | oui |
| Commune visée par un boost : refus avec le nombre (décision a) | `test_commune_boost_guard.py` | oui pour l'état au moment de la désactivation (voir M1, M2) |

### Vérifications faites en plus
- **Droits :** 11 acteurs (anonyme, client, professionnel, ambassadeur, modérateur, chacun avec et
  sans `is_staff`, admin désactivé) × 17 chemins × 7 méthodes : uniquement 401, 403 ou 405, aucune
  écriture, aucune trace.
- **Suppression concurrente, transactions réelles, quatre types, deux ordres :** aucun lien perdu.
  La suppression d'abord : l'utilisation attend puis échoue ; l'utilisation d'abord : la suppression
  passe et l'utilisation échoue à la validation (m3).
- **Interblocage :** 6 activations, 6 commandes, 3 désactivations et `process_boosts` simultanés :
  aucun interblocage ; les désactivations sont refusées.
- **Commandes simultanées d'une commune :** le verrou partagé ne les sérialise pas (seconde commande
  en 26 ms pendant qu'une autre tient le verrou).
- **Vitrines et annonces :** impossible de prendre un métier, quartier ou catégorie désactivé qu'on
  n'a pas, ni de le reprendre après retrait.
- **`load_referentials` :** premier chargement (table de suivi vide), rechargement, commune et
  catégorie supprimées puis rechargées, commune recréée (ses anciens quartiers restent absents),
  catégorie rétrogradée sans créer de troisième niveau, désactivation conservée.
- **Cache public et trace :** liste à jour après renommage, désactivation, réactivation et
  suppression ; trace exacte ; rien sur un PATCH sans changement.
- **Saisies :** longueurs, position négative, trop grande ou booléenne, caractère nul, champs
  inconnus, coordonnées mal formées, corps non objet, filtres invalides : 400 (sauf m1).

### Mutations (backoffice et referentials, 276 tests)
20 mutations propres à la QA. 17 détectées : droit sans `is_staff`, comptage des commandes et des
annonces, verrou partagé, commune ou racine inactive, catégorie avec enfants, suivi après simple
désactivation, vitrine et annonce, trace, garde rejouée, `select_related`.
3 survivantes : retrait du verrou consultatif (m6) ; comptage des annonces supprimées (la
suppression archive aussi : filtre redondant, non couvert) ; `_default_manager` dans `usage`
(équivalente, aucun gestionnaire ne filtre).

## 4. Problèmes

### [MAJEUR] M1 – Un paiement tardif démarre un boost dans une commune désactivée
- **Où :** `backend/apps/payments/services.py` `_confirm` ; `backend/apps/payments/boosts.py:123`
  (`_open_orders_in`) et `activate_boost` ; `backend/apps/listings/boost_services.py` `start_boost`.
- **Observé :** commande expirée, échouée, ou échue non balayée : la désactivation répond 200. La
  confirmation de l'opérateur arrive ensuite : commande `paid` (`paid_late`), puis
  `service_activated`, annonce `boosted` dans la commune inactive, `refund_due_at` nul. L'acheteur a
  payé une mise en avant sans effet, et la commande n'est pas dans la liste « à rembourser »
  (`mark_refunded` la refuse).
- **Attendu :** ne pas démarrer un boost dans une commune inactive ; par exemple marquer la commande
  « à rembourser ». Décision de produit à prendre.
- **Reproduire :** `create_order`, `mark_pending`, attendre 20 min, désactiver la commune,
  `mark_paid`, puis livrer `payment.order_paid`. Vérifié pour les trois états.
- **Pourquoi pas BLOQUANT :** la décision (a) porte sur ce qui est payé ou en attente au moment de la
  désactivation ; il faut un paiement confirmé hors délai dans une commune désactivée entre-temps ;
  la réactivation rend son effet au temps restant.

### [MAJEUR] M2 – Déplacer un quartier fait perdre l'effet d'un boost payé
- **Où :** `backend/apps/referentials/write_services.py` `_commune` / `update`.
- **Observé :** un PATCH `commune` sur un quartier est accepté alors que des boosts payés y courent.
  L'annonce sort du filtre de la commune payée et n'est pas en tête dans la nouvelle.
- **Attendu :** même règle que (a) (refus), ou acceptation explicite par l'utilisateur.
- **Reproduire :** `test_moving_the_quartier_removes_the_boost_from_the_commune_search`.
- Signalé par le développeur (handoff §9.2) ; un changement de quartier par le professionnel a déjà
  le même effet.

### [MINEUR] m1 – Un caractère de substitution isolé provoque une erreur 500
- **Où :** `backend/apps/backoffice/api/referential_serializers.py:347` (`OneLineField`).
- **Observé :** `{"code": "n3", "name": "a\ud800b"}` lève `UnicodeEncodeError`.
- **Attendu :** 400. Refuser aussi la catégorie Unicode `Cs`. Administrateurs seulement.

### [MINEUR] m2 – `usage()` ignorerait une relation déclarée avec `related_name="+"`
- **Où :** `backend/apps/referentials/selectors.py` `usage` ; `test_every_reference_to_a_referential_is_known`.
- **Observé :** `_meta.related_objects` omet les relations cachées (vérifié avec un modèle d'essai).
  Ni le comptage ni le test de garde ne la verraient ; en `CASCADE`, les lignes seraient effacées.
  Le handoff affirme qu'une relation future est comptée d'office. Aucune relation actuelle concernée.
- **Attendu :** `_meta.get_fields(include_hidden=True)`, liaisons automatiques ManyToMany exclues.

### [MINEUR] m3 – Qui utilise un élément pendant sa suppression reçoit une erreur 500
- Contrainte différée : `IntegrityError` à la validation. Aucune donnée perdue. Connu (handoff §10).
  Les commandes de boost ne sont pas concernées (verrou partagé, 400).

### [MINEUR] m4 – La désactivation peut rester bloquée sans moyen d'agir
- **Où :** `backend/apps/payments/errors.py:203`, `boosts.py:123`.
- Une commande non payée suffit 15 minutes, renouvelable sans coût dans la limite des quotas. Un
  boost arrêté par une suspension bloque tant qu'elle dure, et une commande `service_activated` n'a
  pas d'action de remboursement, que le message laisse pourtant attendre. `details` ne donne qu'un
  nombre, sans identifier les commandes ou annonces.

### [MINEUR] m5 – Des commandes continues peuvent retarder la désactivation
- Les nouveaux verrous `FOR SHARE` passent devant une désactivation en attente, qui tient pendant ce
  temps le verrou de toutes les écritures de référentiels. Essai forcé (6 porteurs qui se
  chevauchent) : 11,6 s. Négligeable au volume actuel.

### [MINEUR] m6 – La sérialisation des écritures n'est couverte par aucun test
- **Où :** `backend/apps/referentials/write_services.py` `lock_writes`.
- Sans le verrou consultatif, les 276 tests passent. C'est lui qui tient la limite à deux niveaux
  face à deux déplacements simultanés de catégories.

## 5. Tâches de suivi proposées
- Trancher M1 et M2.
- m1, m2, m6 : correctifs courts.
- BE-062-a : tant qu'elle n'est pas faite, **désactiver un métier le fait disparaître des vitrines
  publiques**, à l'inverse de la décision (b). Ne désactiver aucun métier en production d'ici là.
- Front : un quartier ou une commune désactivés apparaissent vides dans `ShopForm` (lu dans le code ;
  le PATCH n'envoyant que les champs changés, la valeur n'est pas effacée) ; à traiter avec BE-062-a.
- Hors tâche : pillow 13.0.0 (CVE-2026-137940), dépendance inchangée par cette branche ; le contrôle
  hebdomadaire `audit` de la CI la signalera.
- Déploiement : ne désactiver aucune commune tant que toutes les instances ne sont pas à jour (§8 du
  handoff).

## 6. Non vérifié
Couverture du front, Playwright, schemathesis, Lighthouse, navigateur réel, pile complète avec
`beat` et `worker`, rouges initiaux rejoués.

---

## 7. Contre-revue (2026-12-31)

**Commit examiné :** 8b079b2 (`c5a0045..8b079b2`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 (M2, laissé sans règle par l'utilisateur) · MINEUR : 5 (m2, m3, m5, m7, m8)

### Suite donnée aux constats
| Constat | État | Vérification |
|---------|------|--------------|
| M1 paiement tardif | **corrigé** | essai réel ci-dessous |
| M2 quartier déplacé | ouvert, par décision : consigne de ne pas déplacer un quartier portant des boosts | consigne présente (handoff §8 et §9) ; rien ne l'impose dans le code |
| m1 erreur 500 | **corrigé** ; mon exemple était faux | voir ci-dessous |
| m2 `related_name="+"` | noté, non corrigé ; handoff rectifié | lu |
| m3 500 en suppression concurrente | noté, non corrigé | lu |
| m4 message de refus | message **corrigé** ; les cas de blocage restent, décrits au handoff §10 | test et lecture |
| m5 désactivation retardée | noté, non corrigé ; la confirmation et le démarrage ajoutent des verrous partagés | lu |
| m6 verrou des écritures sans test | **corrigé** | test de deux déplacements simultanés, lu et vert |

### M1 rejoué
36 cas : commande expirée, échouée, ou échue non balayée × premier achat ou second achat de la même
annonce × confirmation directe, webhook Orange, vérification Orange, `refresh_order_status`, webhook
MTN, vérification MTN.
- 26 cas confirmés : commande `paid` avec `refund_due_at` dès la confirmation, `boost_state =
  to_refund`, aucun boost. Puis réactivation avant traitement, événements livrés deux fois,
  confirmation rejouée, balayage : rien ne change. Une seule notification `boost_refund_due`, à
  l'acheteur, aucune `boost_started`. `mark_refunded` accepte, et se rejoue.
- 10 cas (commande échouée, hors confirmation directe) : l'opérateur ne peut plus confirmer, la
  référence d'interrogation ayant été effacée à l'échec. La commande reste `failed` ; le webhook
  répond 503 et trace l'anomalie `unusable_confirmation`. Comportement antérieur à BE-062, identique
  quelle que soit la commune.
- Non touchés : boost en cours dans une autre commune (même annonce), paiement tardif dans une commune
  active, commande qui n'est pas un boost.

### Concurrence
- 40 tours avec confirmations, démarrages, trois désactivations et `process_boosts` simultanés :
  10 désactivations passent et 30 sont refusées ; aucune commune inactive avec un boost restant ou une
  commande payée sans marque ; aucun interblocage.
- 3 `load_referentials` pendant 10 confirmations et démarrages : aucune erreur.
- Désactivation arrêtée avec la commune verrouillée, avant ses comptages, pendant qu'une confirmation
  ou un démarrage tient la commande : l'autre attend, la désactivation est refusée, aucun
  interblocage.
- `test_a_boost_activation_and_a_deactivation_do_not_deadlock` modifié : **pas un affaiblissement**.
  Il exige toujours l'absence d'interblocage (`activated == [None]`) et le refus ; l'attente exigée
  découle du verrou partagé voulu. « La désactivation ne verrouille ni commande ni annonce » reste
  exact ; elle attend la fin de la transaction qui tient la commune, et personne qui tient la commune
  n'attend la désactivation. La docstring du test (« sans jamais attendre la commande ni l'annonce »)
  s'entend des verrous de ces lignes, pas de la durée.

### m1 tranché par requêtes brutes (`runserver`, jeton réel)
| Requête | c5a0045 | 8b079b2 |
|---------|---------|---------|
| Substitut dans `name`, `code`, `synonyms` | 400 | 400 |
| Substitut en nom de champ inconnu (référentiels et `POST /shops/`) | **500** | 400 |
| Substitut dans `trades`, clés d'`opening_hours` ou `location` | 400 | 400 |
| Nom de champ inconnu accentué | 400, nom intact | 400, nom intact |

Le développeur a raison : le 500 que j'avais signalé sur `name` venait du client de test, qui échoue
à l'encodage avant l'envoi. Le seul 500 venait d'un nom de champ inconnu. Aucune régression trouvée.

### Discipline TDD
Tests avant le code : `cba0daa`, `cb0fd17`, `a5b7b0a`, `d380626`, puis `df14908`, `32430f9`. Rouge
rejoué sur `d380626` : 18 failed, 42 passed, conforme au handoff. `a258a60` ajoute après coup un test
(commande non boost), annoncé ; son seul rôle est de fixer une condition déjà écrite.

### Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| Suite complète avec couverture | 6605 passed, 1 failed, 2 skipped, couverture 98,66 % (28 min 35 s) |
| Échec | `test_gunicorn_default_metrics.py::test_default_directory_gives_stable_increasing_readings` : `TimeoutError` sous charge, fichier non touché ; relancé seul, 3 passed |
| `test_celery_log_redaction.py` (instabilité signalée) | 30 exécutions du fichier sous charge : 30 réussies ; non reproduit ; fichier non touché |
| `ruff`, `ruff format --check`, `mypy` (598 fichiers), `bandit`, `makemigrations --check` | sans erreur |
| Schéma OpenAPI régénéré | identique ; ni `openapi/` ni `frontend/` modifiés depuis c5a0045 |

### Mutations sur le nouveau code (8)
5 détectées : `FOR KEY SHARE`, ordre des vérifications au démarrage, marque existante ignorée,
événement de remboursement absent, désactivation sans verrou de ligne.
3 survivantes : vérification à la confirmation limitée à `paid_late` (sans effet observable par les
voies normales, une commande payable bloquant la désactivation), m7 et m8.

#### [MINEUR] m7 – L'ordre des verrous n'est pas fixé par un test
- **Où :** `backend/apps/payments/boosts.py` `guard_commune_deactivation`.
- Une garde qui verrouillerait les commandes (`select_for_update`) créerait un cycle avec la
  confirmation (commande puis commune) ; les 918 tests passent. Le code actuel ne le fait pas.

#### [MINEUR] m8 – Rien ne vérifie que les noms de champs accentués restent intacts
- **Où :** `backend/apps/core/api/fields.py:44`.
- Remplacer l'encodage par `encode("ascii", ...)` abîme les noms accentués dans `details` ; aucun
  test ne le voit (4948 tests). Le comportement actuel est correct.

### Non vérifié
Front (lint, typage, vitest : aucun fichier modifié depuis la première revue), Playwright,
schemathesis, pile complète avec `beat`, `worker` et courtier, opérateurs de paiement réels.
