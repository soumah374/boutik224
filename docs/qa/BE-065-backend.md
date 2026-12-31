# Rapport QA BE-065 – backend

**Date :** 2026-12-31
**Commit examiné :** 87d58ad (`feat/BE-065-parametrage`, diff `origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Revue de sécurité comprise (prix, droits d'administration). Aucun défaut de comportement trouvé sur les prix, les droits ou les échéances acquises ; les deux MAJEUR sont des règles de droit acquis correctes dans le code mais qu'aucun test ne défend.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Durées réglables, historique daté | 85e51f2 | 839223d | oui |
| Durées appliquées à la date du droit | ce12861 | 938e003 | oui |
| Saisie et retrait des tarifs | 4c26986 | 2b73960 | oui |
| Back-office et prix avant commande | 856f401 | 7777a27, 4145477 | oui |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur chaque commit `test` (ImportError `parameters`, `tariff_services`, `SettingChange` ; 10 échecs et 5 succès sur les durées par module ; 6 échecs sur les prix).

Tests existants modifiés (`test_listing_visibility`, `test_listing_photos`, `trust/test_lists`) : +1 requête attendue chacun, due à la lecture de `core.DurationChange`. Légitime : les assertions de constance selon la taille de la liste sont conservées. La retouche de `test_the_list_reads_the_durations_once` dans 938e003 n'affaiblit rien.

## 2. Résultats automatiques
| Vérification | Commande (conteneur `btk-img`, base PostGIS dédiée) | Résultat |
|---|---|---|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 6363 passed, 2 skipped, 0 échec (20 min 52 s) ; 98,61 % |
| Lint / format | `ruff check`, `ruff format --check` | OK (576 fichiers formatés) |
| Typage | `mypy .` | OK (576 fichiers) |
| Sécurité | `bandit`, `pip-audit` | bandit OK ; pip-audit : seule la CVE Pillow déjà acceptée (`ci/pip-audit-ignore.txt`) |
| Migrations | `makemigrations --check` ; `core.0008`, `payments.0008`, `backoffice.0002` défaites puis réappliquées | OK, aucune différence ; tables nouvelles seulement |
| Contrat OpenAPI | schéma régénéré (`--validate --fail-on-warn`) et comparé | identique ; face à `origin/main` : 6 chemins ajoutés, aucune opération ni schéma existant modifié hors descriptions |
| Client TypeScript | `npm run api:generate` (Node 22), `typecheck`, `lint` | identique, OK |
| schemathesis, mutmut | — | non lancés (schemathesis et mutmut absents de l'image) ; 32 mutations manuelles à la place |
| Bundle, Lighthouse, Vitest, Playwright | — | sans objet (seul le client généré change côté front) |

### Mutations manuelles (32)
24 détectées : valeur courante au lieu de la date du droit (contestation, avis, récompense, attente du boost, expiration d'annonce, message de récompense), valeur initiale non figée, borne non contrôlée, tarif annulé ou retiré, retour d'un ancien prix, priorité commune/général, date passée, rejeu, conflit, verrou, modérateur admis, trace en double, tarif à venir visible.

8 survivantes : M1 et M2 ci-dessous, puis report d'archivage annoncé (m1), égalité exacte (`Schedule.at` en `>=`, SQL en `__gt`), « dernière échéance » dans le SMS de solde, `is_staff` non exigé (m2), et création de carte à la valeur courante (sans effet observable tant qu'un passage protège la carte).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---|---|---|
| Un changement de tarif ne vaut que pour les nouvelles commandes | `test_a_new_tariff_applies_to_new_orders_only` | oui |
| Lecture des tarifs par le module paiements | idem, `test_a_future_tariff_waits_for_its_date`, `test_the_prices_in_force_for_a_commune` | oui |
| Historique, aucune ligne modifiée | `test_an_immediate_tariff_replaces_the_price_and_keeps_the_history`, `test_lines_are_neither_changed_nor_deleted`, `test_each_line_has_its_state` | oui |
| Commandes existantes inchangées | `test_a_new_tariff_applies_to_new_orders_only` (rejeu avec la même clé vérifié par la QA : même montant) | oui |
| Durées métier réglables avec bornes | `core/tests/test_parameters.py`, `test_an_administrator_changes_a_duration_and_it_is_traced` | oui |
| Droit acquis jamais raccourci | `*/tests/test_business_durations.py` | partiel : M1, M2 |
| Administrateur seul, trace | `backoffice/tests/test_settings_api.py` | oui |

### Vérifications complémentaires (scénarios jetables, hors branche)
- Raccourcir puis rallonger l'expiration, publication à l'instant exact du changement : états conformes à J+40, J+60, J+120.
- Retrait du tarif en vigueur avec un tarif prévu : aucune vente jusqu'à la date prévue (liste vide, commande 409).
- Deux administrateurs simultanés : sérialisés, trace 30→40 puis 40→50.
- Entrées hostiles (NUL, substituts, dates extrêmes, booléens, montants et identifiants énormes, curseur invalide) : 400 ou 404, aucun 500.
- Droits : modérateur, professionnel, admin désactivé, anonyme refusés ; la liste des prix n'expose ni tarif à venir ni auteur.
- `EXPLAIN ANALYZE` sur 300 000 annonces avec 0, 1, 5 et 50 changements : les index partiels `listing_expiry_due_idx` et `listing_archive_due_idx` restent utilisés (BitmapOr).

## 4. Problèmes
### [MAJEUR] M1 – Protection d'une carte par un passage ancien : aucun test
- **Où :** `backend/apps/loyalty/reward_services.py:135` ; `backend/apps/loyalty/tests/test_business_durations.py:96`
- **Observé :** remplacer la durée en vigueur à la date de chaque passage par la durée courante laisse les tests verts. Le test existant crée la carte et les passages au même instant : la date de création protège la carte et masque la règle.
- **Attendu :** carte créée à J0, passage à J200 sous 365 jours, réglage à 90 jours à J210 : à J370, la carte et ses tampons restent. Le code livré le fait ; une régression effacerait des tampons sans alerte.
- **Reproduire :** dans `_inactive_cards`, remplacer `inactivity.running("created_at", now)` par `Q(created_at__gt=now - inactivity.at(now))`. Le scénario ci-dessus passe sur le code livré et échoue sur le mutant.

### [MAJEUR] M2 – Report de l'échéance d'un boost payé : aucun test après changement de durée
- **Où :** `backend/apps/payments/boosts.py:101`
- **Observé :** remplacer `_window(order)` par la durée courante dans `_postpone_deadline` laisse les tests verts.
- **Attendu :** deux commandes payées sous 30 jours, réglage à 3 jours, la seconde reportée par le boost d'une autre commune : échéance = fin du boost + 30 jours. Le code livré le fait ; une régression mettrait trop tôt un boost payé « à rembourser ».
- **Reproduire :** `later = blocked_until + activation_windows().at(timezone.now())`, puis le scénario ci-dessus (vert sur le code livré, rouge sur le mutant).

### [MINEUR] m1 – Date d'archivage annoncée non testée après changement
- **Où :** `backend/apps/listings/lifecycle_services.py:50`. `archive_after.at(timezone.now())` survit : `archives_at` pourrait contredire la tâche périodique sans qu'un test échoue.

### [MINEUR] m2 – Cas de bord sans test
- Instant exact d'un changement (`core/parameters.py:89` et `:110`) : Python et SQL concordent, rien ne l'impose.
- `is_staff` (`backoffice/settings_services.py:25`) : aucun test avec un rôle administrateur sans `is_staff`.
- `loyalty/balance_services.py:56` : aucun test avec deux récompenses de validités différentes.

### [MINEUR] m3 – Confirmer la valeur par défaut ne la fige pas
- **Où :** `backend/apps/core/parameters.py:167`
- **Observé :** `PUT .../durations/listing_expiry/ {"value_days": 60}` sur une base vierge répond 200 sans ligne ni trace ; avec `LISTING_EXPIRY_DAYS=10` ensuite, la valeur passe à 10, y compris pour les annonces existantes.
- **Attendu :** figer la première saisie, ou le dire dans l'API et le handoff. Concerne les trois durées réglées par variable d'environnement. Le comportement d'un changement de variable est antérieur à la tâche.

### [MINEUR] m4 – Valeur en base hors bornes appliquée telle quelle
- **Où :** `backend/apps/core/parameters.py:134`
- **Observé :** une ligne `review_window = 1000000` (écriture directe, ou bornes resserrées plus tard) est appliquée et affichée avec `max_days: 365` ; une valeur plus grande encore ferait déborder les calculs de dates. Aucune saisie par l'API ne le permet.

### [MINEUR] m5 – Une requête de plus par élément dans les tâches, pas seulement par lot
- **Où :** `payments/boosts.py:44` (chaque commande payée de `process_boosts`, deux en cas de report), `loyalty/reward_services.py:155` (chaque carte fermée), `loyalty/events.py:49` (chaque message).
- **Observé :** le handoff annonce « une requête de plus par liste ou par lot ». À rapprocher du suivi BE-048 M3 (alléger `process_boosts`).

### [MINEUR] m6 – « Ancienne valeur » d'un tarif dans la trace
- **Où :** `backend/apps/payments/tariff_services.py:73`
- **Observé :** pour un tarif à venir, elle est calculée à la saisie et peut être dépassée si un autre tarif est saisi avant la date d'effet ; pour le premier tarif propre à une commune, elle vaut `null` alors que le prix général s'y appliquait.

## 5. Tâches de suivi proposées
- Ajouter les tests de M1, M2 et m1 (scénarios ci-dessus).
- Frontend : montrer `amount` de la commande avant de payer (le prix listé peut avoir changé entre-temps), ne coder aucune durée en dur.
- Déploiement : ne rien saisir avant que `api`, `worker`, `beat` et `worker-notifications` soient à jour ; après un retour arrière, l'ancienne version revendrait un tarif retiré.
- Hors tâche : `npm audit --audit-level=high` signale 2 vulnérabilités hautes et 2 critiques dans des dépendances que la branche ne change pas.
- Les points « à valider » du handoff (§9) restent à trancher par le responsable ; la QA n'y a relevé aucun défaut.

## Contre-revue (2026-12-31)

**Commit examiné :** bf569cd (diff `0e75eac..bf569cd` : 727635f, 5dc0121, 4540d39, bf569cd)
**VERDICT : APPROUVÉ** — BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 2 (m4, m5, gardés en dette)

### Constats repris
| Constat | État | Vérification |
|---|---|---|
| M1, M2, m1, m2 | levés | les mutations d'origine sont toutes détectées par les nouveaux tests (protection de carte, report de boost, date d'archivage, instant exact en Python et en SQL, SMS de solde, `is_staff`) |
| m3 | corrigé | la première saisie égale au défaut est écrite et tracée ; rejeu sans doublon |
| m6 | corrigé | l'ancienne valeur est le prix applicable à la date d'effet ; limite restante (trace figée) notée en dette, acceptable |
| m4 | ouvert | dette inscrite au handoff §10 |
| m5 | ouvert | handoff §6 corrigé ; requêtes par élément à traiter avec BE-048 M3 |

La survivante « création de carte à la valeur courante » subsiste, sans effet observable tant qu'un passage protège la carte.

### Scénarios jetables (hors branche)
- Ancienne valeur : premier général `null` ; premier communal = général ; communal suivant = communal ; après retrait communal = général ; à venir = général prévu à cette date (y compris au même instant), ou général actuel avant elle ou s'il est annulé ; après retrait général sans remplaçant `null`.
- Cinq paires de saisies simultanées (général et communal) : sérialisées, anciennes valeurs cohérentes.
- Saisie du défaut pour les sept durées, deux fois : 7 lignes et 7 traces (`défaut → défaut`), valeur identique à toute date avant et après, donc aucune échéance acquise modifiée.
- Deux administrateurs en première saisie simultanée : valeurs égales, 1 ligne ; valeurs différentes, 2 lignes chaînées.

Les quatre mutations des correctifs (ancien calcul de m6, prix lu à la saisie, ancienne règle de m3, rejeu réécrit) sont détectées.

**Test existant modifié :** « saisir la valeur courante n'écrit rien » devient « saisir la valeur déjà saisie n'écrit rien ». Légitime : la règle a changé avec m3, l'assertion d'absence de doublon est conservée et un test couvre la nouvelle règle.

**TDD :** 5dc0121 (tests) précède 4540d39 (correctif). 727635f ajoute des tests à un code déjà juste, vérifiés par mutation.

### Résultats automatiques
| Vérification | Résultat |
|---|---|
| `pytest` sur core, payments, backoffice, loyalty, listings, trust | 4716 passed, 2 skipped, 0 échec (11 min 36 s) ; suite complète et couverture laissées à la CI |
| `ruff check`, `ruff format --check`, `mypy` (576 fichiers), `bandit` | OK |
| `makemigrations --check` | aucune différence |
| Schéma OpenAPI et client TypeScript régénérés | identiques ; seule la description de `PUT .../durations/{key}/` a changé depuis la revue ; `typecheck` et `lint` OK |
