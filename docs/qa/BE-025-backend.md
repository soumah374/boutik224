# Rapport QA BE-025 – backend

**Date :** 2026-12-25
**Commit examiné :** `8049376` (branche `feat/BE-025-expiration-annonces`, diff `origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 5

`docs/specs/` n'est pas dans le dépôt : « États 4.7 » n'a pas pu être lu.

## Jugement sur « le propriétaire est notifié »

L'événement seul est **acceptable pour fusionner**, pas pour la mise en production.

- La notification (push, repli SMS, modèles de messages) est l'objet de BE-061 (MVP, à faire). BE-025 ne dépend que de BE-024, et construire ce module dépasse la tâche (estimée à 1 j).
- Le précédent `listing.published` (BE-024, approuvé) suit le même schéma, mais la notification n'y était pas un critère. Le critère de BE-025 est donc **rempli en partie** : voir M1.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté | Échec reproduit par la QA |
|---|---|---|---|---|
| Réglages bornés | `b09e1ec` | `817f6bd` | oui | `ImportError validate_int_range` |
| Expiration, archivage | `967dda5` | `606cecd` | oui | `ImportError lifecycle_services` |
| Reprise de l'ancienneté | `c94e4d1` | `606cecd` | oui | 1 échec (`NotNullViolation`) |
| Événements, lots, robustesse | `41ead4c` | `8e58347` | oui | 12 échecs |
| `SKIP LOCKED` | `ceff041` | `ae02682` | oui | 4 échecs (verrou attendu), 2 verts |
| Dates dans l'API | `952b77c` | `3ef04dc` | oui | 4 échecs (`KeyError: 'expires_at'`) |

Preuve d'échec initiale dans le handoff : **non** (M4). Les six commits de test ont été extraits et rejoués : tous rouges avant le code.

`8e58347` (feat) modifie aussi des tests : position du faux chronomètre (mécanique, justifiée) et borne haute de `LISTING_LIFECYCLE_MAX_SECONDS` passée de 3600 à 1500 (voir m2). Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `pytest` en quatre parties, `--cov-append` | 2927 passés sur 2927 collectés ; couverture 99 % |
| Lint / format | `ci_checks.sh lint` | OK (399 fichiers) |
| Typage | `ci_checks.sh typecheck` | OK |
| Sécurité | `ci_checks.sh bandit`, `audit` | OK ; aucune vulnérabilité connue (1 exception existante) |
| Migrations | `ci_checks.sh migrations` | `No changes detected` |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique ; ajouts seuls (`expires_at`, `archives_at`) |
| Client TypeScript | `openapi-typescript` (binaire du checkout principal) puis `diff` | identique |
| schemathesis | — | non lancé (pas d'API démarrée) |
| Frontend (typage, tests, Playwright) | — | non lancé ; seul le fichier de types généré change |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---|---|---|
| J+59 inchangée, J+60 expirée (borne à la seconde) | `test_a_listing_expires_after_sixty_days_without_update` | oui |
| Archivage à J+150 | `test_an_expired_listing_is_archived_ninety_days_later` | oui |
| Paramètres modifiés pris en compte | `test_changed_durations_are_applied` | oui |
| « Sans mise à jour » | `test_a_change_by_the_owner_restarts_the_delay`, `test_other_writes_do_not_restart_the_delay` | oui |
| Changement d'état et événement ensemble | `test_the_state_and_its_event_are_written_together` | oui |
| Le propriétaire est notifié | `test_one_event_per_shop_names_every_expired_listing` (événement seul) | partiel (M1) |

### Points éprouvés sans défaut
- **Transitions :** seules `published`/`boosted` vers `expired` et `expired` vers `archived`, par le système, via `transition_to`.
- **Concurrence :** vente, suspension, modification et double exécution non attendues ni écrasées ; seules les lignes d'annonces sont verrouillées ; la tâche ne prend aucun autre verrou, donc pas de nouvel ordre de verrouillage (lecture du code).
- **Rejeu et replanification :** une annonce déplacée ne correspond plus aux critères ; la suite n'est planifiée que si l'exécution a avancé, donc pas de boucle (lecture du code ; garde non testée, m1).
- **Confidentialité :** dates `null` pour l'anonyme et le tiers. Aucune requête ajoutée par annonce (`shop` déjà chargée ; test de requêtes constantes de BE-024 vert).
- **Événements et journaux :** identifiants seuls ; type d'erreur sans message.
- **Migration :** 200 000 lignes reprises (`refreshed_at = updated_at`) ; retour à `0004` puis réapplication OK.

### Mutations (sur une copie dans `qa_scratch/`, code de production intact)
15 détectées sur 18 : bornes `<=`, filtre `is_active`, `skip_locked`, `of=self`, tri du lot, PATCH vide, publication, contrôle du propriétaire, gel de vitrine dans les dates, atomicité du lot, point de sauvegarde, arrêt à la première vitrine en échec, signalement d'interruption, reprise de la migration.

**Survivantes :** vitrine `draft`/`closed` acceptée à l'expiration ; filtre `anonymized_at` retiré de l'archivage ; garde « replanifier seulement si progrès » retirée. Vérifiée à part : bornes des réglages élargies (m2).

## 4. Problèmes

### [MAJEUR] M1 – Personne n'est prévenu, et l'événement est consommé sans effet
- **Où :** `backend/apps/listings/lifecycle_services.py:86` ; `backend/apps/core/tasks.py:142`.
- **Observé :** aucun handler pour `listing.expired` ni `listing.archived`. `dispatch_event` boucle sur une liste vide : le message est acquitté, sans échec ni reprise. La ligne d'outbox reste marquée publiée. Aucun écran n'affiche `expires_at`. La fiche BE-061 ne cite pas ces événements.
- **Attendu :** le propriétaire est notifié avant que l'archivage, définitif, ne s'applique.
- **Reproduire :** `grep -rn "listing.expired\|listing.archived" backend/apps --include=events.py` (vide).
- **Suite :** ajouter les deux événements à BE-061 (avec une alerte avant échéance) et ne pas activer la tâche en production avant, sauf accord écrit du responsable du projet. Les événements émis d'ici là ne seront pas rejoués seuls.

### [MAJEUR] M2 – Réactivation : archivage définitif au premier passage, sans délai pour agir
- **Où :** `backend/apps/listings/listing_selectors.py:110-120`.
- **Observé :** une annonce expirée, vitrine suspendue au-delà de l'échéance puis rétablie, est archivée à l'exécution suivante. Même effet pour un compte désactivé puis réactivé. Le handoff parle de « délai gelé » : le délai n'est pas suspendu, seule son application est différée. Le test `test_a_hidden_shop_freezes_the_delays` fige ce comportement.
- **Attendu :** après réactivation, un délai permettant de remettre en vente (ou un choix produit écrit).
- **Reproduire :** publier à J0, lancer à J+60 (expirée), `suspend_shop` puis `reinstate_shop` à J+149, lancer à J+150 : `archived`. Variante compte : `is_active=False` à J+60, `True` à J+300, lancer à J+301 : `archived`.
- **Voisin :** une annonce rétablie après 60 jours de suspension expire à l'exécution suivante (réversible, et conforme au handoff).

### [MAJEUR] M3 – Migration sans défaut en base : le code précédent ne peut plus créer d'annonce
- **Où :** `backend/apps/listings/migrations/0005_listing_lifecycle.py:22-26` ; `backend/apps/listings/models.py:232`.
- **Observé :** Django retire le défaut après l'ajout de la colonne `NOT NULL`. Entre la migration et le déploiement (ordre demandé par le handoff), ou après un retour arrière de l'application seule, toute création échoue.
- **Attendu :** `db_default=Now()`, comme `shops/0004` et `accounts/0009` le font avec `db_default` pour ce cas.
- **Reproduire :** après `migrate listings 0005`, insérer dans `listings_listing` sans `refreshed_at` : `ERROR: null value in column "refreshed_at" ... violates not-null constraint`.

### [MAJEUR] M4 – Handoff sans preuve de l'échec initial
- **Où :** `docs/handoffs/BE-025.md`.
- **Observé :** pas de sortie ROUGE, pas de tableau critère vers test, pas de liste des commits, ni les sections du gabarit.
- **Attendu :** `docs/handoffs/TEMPLATE.md`. Non bloquant car les échecs ont été reproduits (section 1).

### [MINEUR] m1 – Gardes non prouvées par les tests
- **Où :** `listing_selectors.py:105`, `:117-118` ; `tasks.py:93`.
- **Observé :** les trois mutations survivantes. Ajouter : vitrine `closed` et `draft` ; expirée d'un compte anonymisé ; interruption sans progrès.
- À noter (lecture du code, non exécuté) : si des annonces en échec épuisent à elles seules le budget, rien n'est replanifié et les vitrines suivantes attendent, chaque jour.

### [MINEUR] m2 – Bornes propres à chaque réglage non testées
- **Où :** `apps/listings/tests/test_listing_lifecycle_settings.py:13-23`.
- **Observé :** les minimum et maximum de `NAMES` ne sont jamais lus. Avec `LISTING_EXPIRY_DAYS` borné à 1–9999 et `MAX_SECONDS` à 3600, les tests du fichier restent verts.
- **Attendu :** pour chaque réglage, min − 1 et max + 1 refusent le démarrage.

### [MINEUR] m3 – Compte redevenu client : annonces archivées sans pouvoir être remises en vente
- **Où :** `listing_selectors.py:110-120`.
- **Observé :** expirée à J+60 puis archivée à J+150, alors que publier exige le rôle pro. Contredit l'intention écrite dans la docstring (« seulement si le propriétaire peut encore agir »).

### [MINEUR] m4 – Migration : données et schéma dans une seule transaction, index non concurrents
- **Où :** `migrations/0005_listing_lifecycle.py`.
- **Observé :** la table reste verrouillée pendant la reprise et la création des index. Sans conséquence au volume d'avant pilote ; durée non mesurée isolément.

### [MINEUR] m5 – Statut de suivi hors liste
- **Où :** `docs/tasks/backend-status.md:66`.
- **Observé :** « En revue » ; les statuts prévus disent « En revue QA ».

## 5. Tâches de suivi proposées
- BE-061 : consommer `listing.expired` et `listing.archived`, prévenir avant l'échéance (M1).
- BE-025-a : délai de grâce à la réactivation, rôle pro à l'archivage, `db_default`, tests manquants (M2, M3, m1 à m3). M3 est peu coûteux à corriger avant la fusion, tant que `0005` n'est appliquée nulle part.
- BE-048 : une annonce boostée expire à 60 jours ; décider si un boost payé repousse l'échéance.
- Frontend : afficher `expires_at` et `archives_at` au propriétaire.
- Déploiement : au premier passage, toutes les annonces sans mise à jour depuis 60 jours expirent d'un coup.
