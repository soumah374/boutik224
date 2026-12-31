# Rapport QA BE-064-a – backend

**Date :** 2026-12-31
**Commit examiné :** 4bdba7f (diff `origin/main...HEAD`, base dbf197f)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Périmètre : preuve de présence à la visite, ordre des verrous, contrat. `docs/specs/` est absent : revue faite sur la fiche, les handoffs, le rapport BE-064 et le code. La décision « position à moins de 500 m, sinon ni badge ni commission » est respectée par le code. Elle repose sur une position déclarée par le téléphone : voir MAJEUR 1.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|--------------|-------------|-----------------|----------------|
| Preuve de présence | 818d7e0 | d0ed411 | oui |
| Ordre des verrous | 042a3dc | 1dca8ed | oui |

Preuve d'échec initiale présente et cohérente : oui, rejouée. 818d7e0 : 20 échecs, 126 passés. 042a3dc : 2 échecs (scan du QR, ambassadeur et équipe), 4 passés. Le test « visite et événement » passait avant le correctif (annoncé) ; il échoue si l'on retire le verrou de `record_activation`.

Tests existants adaptés : relus un à un, rien de supprimé, ignoré ni affaibli. Les assertions de confidentialité visent désormais la position de la visite (distincte de celle, publique, de la boutique). Deux cas « vitrine sans position » passent par une visite de l'équipe.

### Mutations (18, `apps/ambassadors` ; `mutmut` non lancé)
| Mutation | Résultat |
|----------|----------|
| Verrou des comptes retiré à la visite ; seul l'auteur verrouillé ; événement sans verrou | tuées |
| `visit_on` sans la vitrine ; sans le jour | tuées |
| Latitude et longitude inversées ; distance tronquée ; arrondie à 10 m | tuées |
| Position de visite non stockée ; position facultative dans l'API ; `details` non vide | tuées |
| **Preuve exigée seulement si la vitrine est active** | **survit** (MAJEUR 2) |
| `visit_on` sans le visiteur ; preuve exigée seulement du rôle `ambassador` | survivent (MINEUR 2) |
| Seul l'ambassadeur verrouillé ; sans `order_by` ; équipe = tout `is_staff` ; distance au lieu vérifié | survivent, effet équivalent ou très faible |

## 2. Résultats automatiques
Image `btk-img`, base PostGIS et Redis propres à la revue, variables de la CI (`CELERY_BROKER_URL` sur Redis, deux clés de chiffrement des réglages de test).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `scripts/ci_checks.sh tests` | passage complet : 6469 passés, 2 ignorés (limite déjà déclarée), 0 échec ; couverture 98,63 % ; `shops/services.py` 99 %, `ambassadors/services.py` 96 % (lignes non couvertes antérieures à la tâche) |
| Lint / format | `ruff check .`, `ruff format --check .` | sans erreur (582 fichiers) |
| Typage | `mypy .` | sans erreur (582 fichiers) |
| Sécurité | `bandit -r apps config` ; `scripts/ci_checks.sh audit` | bandit sans constat ; aucune vulnérabilité (1 exception déjà déclarée) |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour |
| Client frontend | `npm ci`, `api:generate`, `typecheck` (node:22) | client identique, typage vert |
| Schemathesis, Playwright, Lighthouse | — | non lancés (aucun écran modifié) |

Contrat : changement incompatible sans nouvelle version (`location` devient obligatoire). Il est voulu par la décision, signalé au handoff §6, et aucun écran ni test e2e n'appelle la route (seul le client généré la mentionne). Non retenu comme BLOQUANT.

### Distance (calcul indépendant)
Points construits par la formule directe de Vincenty (WGS84), écrite à part de PostGIS, aux latitudes 7,2 ; 9,5092 (Conakry) et 12,5, dans 24 directions : acceptés à 499,99 et 499,999 m, refusés à 500,001 et 500,01 m. La requête émise est `ST_Distance(location::geography, point::geography)`, donc en mètres sur l'ellipsoïde. Ordre longitude puis latitude correct ; une inversion est refusée.

Entrées aberrantes, toutes en 400 sans écriture : `NaN`, `Infinity`, `1e400`, entier de 400 chiffres, chaînes, booléens, latitude et longitude inversées, signe faux, clé en trop, tableau, texte, objet vide, corps non objet, JSON cassé.

### Refus
Contenu et nombre de lignes de toutes les tables identiques avant et après un `visit_too_far` et un `shop_location_required` ; aucune instruction `INSERT`, `UPDATE` ou `DELETE`. Réponse `{code, message, details: {}}`, sans position ni distance ; journaux : ligne d'accès et « Conflict » avec le chemin.

Rejeu le même jour : 200, inchangé. Refus puis essai proche : 201. Passage de minuit : la visite de la veille n'excuse pas la distance (MINEUR 4).

### Concurrence (vraies transactions)
390 tours (13 paires × 30, départs décalés de 0 à 30 ms) : visite contre scan du QR, avis, signalement, fidélité, suppression du compte de l'ambassadeur et du professionnel, suspension, retrait du badge, visite de l'équipe, événement d'activation, modification de la vitrine, désactivation du code, rattachement. Aucun interblocage. Témoin sans le verrou des comptes à la visite : la même sonde provoque des `deadlock detected` sur le scan et sur l'avis. L'ordre compte, vitrine, inscription retenu par le développeur est le bon.

### Visites déjà en base
Conforme au handoff §8 : une visite ancienne sans position compte encore et ouvre la commission à l'activation. Requête SQL exécutée sur des données construites : elle renvoie la visite sans position, celle à 500,1 m et celle d'une vitrine sans position ; elle écarte la visite à 499,9 m et les visites de l'équipe (MINEUR 3).

Un premier passage complet, machine très chargée, a donné 6468 passés et 1 échec : `test_cost_stays_linear_on_repeated_numbers_and_prices` (mesure de temps dans `core`, non touché par la branche). Son fichier seul passe sur la branche comme sur `origin/main` (1610 passés), et le second passage complet est vert. Test instable sous charge, à suivre.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre (`test_visit_proximity.py`) | OK |
|---------|------------------------------------------------|----|
| Visite sans position refusée | `test_a_visit_without_position_is_refused`, `test_the_api_requires_the_position` | oui |
| Visite à plus de 500 m refusée | `test_a_visit_further_than_500_metres_is_refused` | oui (vitrine active seulement, MAJEUR 2) |
| Visite proche : badge et commission | `test_a_visit_on_the_spot_gives_the_badge_and_the_commission` | oui |
| Verrou du compte avant la vitrine | `test_concurrency.py` (deux tests) | oui |

Aucune autre voie trouvée pour ouvrir une commission ou poser le badge : admin Django (visites et commissions en lecture seule, action réservée à l'équipe), `mark_field_verified` appelé par la seule visite, événement d'activation limité à une visite déjà enregistrée de l'ambassadeur. Exceptions : visites anciennes (ci-dessus) et ambassadeur devenu membre de l'équipe (MINEUR 1).

## 4. Problèmes

### [MAJEUR 1] La preuve se contourne sans se déplacer
- **Où :** `backend/apps/ambassadors/services.py:298-318` (`_record_visit`), `api/views.py` (`VisitView`).
- **Observé :**
  - (a) Essais refusés ni comptés à part ni tracés. Seule la limite générale s'applique : 300 requêtes par minute et par compte (429 au 301e essai), ouverte si Redis tombe. Sur une vitrine non publiée (404 en public), en balayant 4 km × 4 km au pas de 700 m, la visite est acceptée au 11e essai, puis la commission s'ouvre à l'activation. Il n'est pas nécessaire de retrouver la position : le premier essai accepté est la visite.
  - (b) Vitrine active : `GET /api/v1/shops/{id}/` publie la position ; recopiée telle quelle, elle donne 201 et une commission.
  - Une application de fausse position fait de même.
- **Attendu :** pour (a), un quota de refus par ambassadeur et par vitrine, et une trace sans position que l'équipe puisse lire. Pour (b), limite propre à une position déclarée : à accepter ou à compenser (contrôle avant versement).
- **Gravité :** les critères de la tâche sont remplis et le handoff §9 annonce ces limites, en sous-estimant (a). Aucun versement n'est automatique. Suivi, pas de blocage. L'équipe n'a aujourd'hui ni distance ni essais refusés pour l'aider à vérifier.
- **Reproduire :** `record_field_visit` ou `POST .../visits/` avec la position lue en public ; ou boucle sur une grille de points jusqu'au 201.

### [MAJEUR 2] Aucun test du refus sur une vitrine pas encore active
- **Où :** `backend/apps/ambassadors/tests/test_visit_proximity.py:45-50` (`signup` active toujours la vitrine).
- **Observé :** remplacer `if not _is_team(actor):` par `if not _is_team(actor) and shop_services.is_active(shop_id):` laisse `apps/ambassadors` vert. C'est pourtant le cas principal de fraude : visite de loin avant l'activation, commission à l'activation. Le code actuel est correct.
- **Attendu :** une visite lointaine sur une vitrine `phone_verified` est refusée, et l'activation qui suit n'ouvre aucune commission.

### [MINEUR 1] Un ambassadeur devenu membre de l'équipe visite sans position, et la commission s'ouvre
`services.py:276-277` et `306`. Après un passage de son compte à `moderator` (admin des comptes, BE-064 mineur C), `record_field_visit` sans position crée la visite et une commission due. Le handoff dit que la visite de l'équipe ne compte pas pour la commission. Demande un geste d'administrateur.

### [MINEUR 2] Deux règles sans test
Une visite de l'équipe le même jour ne remplace pas celle de l'ambassadeur (`visit_on` sans le visiteur survit) ; un profil actif dont le rôle a été changé en `client` doit toujours donner sa position.

### [MINEUR 3] Limites de la requête du handoff §8
Elle est juste pour ce qu'elle annonce. Comparant à la position actuelle, elle ne montre pas une visite lointaine sur laquelle la boutique a ensuite été déplacée (vérifié), et ne dit pas si la commission est ouverte ou payée.

### [MINEUR 4] Rejeu après minuit
Visite acceptée à 23 h 59, demande renvoyée à 00 h 00 après avoir quitté les lieux : 409 `visit_too_far` alors que la visite de la veille est enregistrée. Rien n'est perdu ; le futur écran devra le prévoir.

### [MINEUR 5] Professionnel qui déplace sa position
Il la met là où se trouve l'ambassadeur, puis la remet avant l'activation : le badge tombe, la commission s'ouvre (vérifié). Suppose une complicité, annoncée au handoff §9.

### [MINEUR 6] Types de contenu annoncés mais inutilisables
`openapi/schema.yml` déclare `x-www-form-urlencoded` et `multipart/form-data` pour la route ; `location` envoyée ainsi répond 400, et le champ est désormais obligatoire.

## 5. Tâches de suivi proposées
- Quota et trace des visites refusées ; distance visible par l'équipe avant versement.
- Tests de MAJEUR 2 et MINEUR 2.
- Règle de commission pour un ambassadeur devenu membre de l'équipe (avec BE-067).
- Écran de visite : géolocalisation, `visit_too_far`, `shop_location_required`.

## 6. À trancher par le responsable du projet
- Visites anciennes sans preuve : les laisser compter (état actuel) ou exiger une nouvelle visite.
- Choix pris sans accord explicite : vitrine sans position refusée ; pas de marge GPS, 500 m inclus (en intérieur, un téléphone peu précis peut être refusé) ; visite de l'équipe sans position et hors commission.
- Contournements du MAJEUR 1 : acceptés avec contrôle avant versement, ou à réduire.

## 7. Non vérifié
Cahier des charges et diagrammes (absents) ; CI GitHub ; schemathesis ; tests, lint et build du frontend, Playwright, Lighthouse, `npm audit` ; `mutmut` ; précision GPS réelle sur le terrain ; relais des événements par beat et worker. L'image de test n'a pas été reconstruite depuis `uv.lock` (seuls `colorama` et `tzdata`, propres à Windows, y manquent).

---

## Contre-revue (2026-12-31)

**Commit examiné :** 16a8bc6 (diff `e33eca2..16a8bc6`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

### Les points de la première revue
| Point | Constat | État |
|-------|---------|------|
| Majeur 1 : essais illimités | quota de 5 refus pour distance par inscription et 24 h ; mon balayage passe encore au 11e essai jugé, mais dans la 3e fenêtre (48 h au moins au lieu de quelques secondes) | réduit, reste ouvert en partie (ci-dessous) |
| Majeur 2 : refus avant activation sans test | ma mutation échoue (14 tests) | corrigé |
| Mineur 1 : ambassadeur devenu modérateur | preuve et quota dus sur sa propre inscription (modérateur et administrateur) ; visite prouvée d'avant conservée ; visites ordinaires de l'équipe inchangées | corrigé, voir nouveau mineur A |
| Mineur 2 : deux règles sans test | mes deux mutations échouent (1 et 3 tests) | corrigé |
| Mineur 3 : requête incomplète | requête du §8 exécutée sur des données : toutes les visites d'ambassadeur, visite d'équipe exclue, `due` sur la visite prouvée et active, distance vide sans position | corrigé |
| Mineurs 4, 5, 6 | annoncés au handoff §9 | ouverts |

### Quota
| Situation (vrai Redis) | Résultat |
|------------------------|----------|
| 40 essais simultanés, lointains, ou lointains et proches mêlés | 5 `visit_too_far`, 35 `rate_limited`, aucune visite |
| Jonction de deux fenêtres | 9 refus jugés en moins d'une seconde ; 10 si une visite acceptée a ouvert la fenêtre |
| Autre ambassadeur sur la même inscription | 404 |
| Même ambassadeur, autre vitrine | quota propre (une inscription par vitrine) ; le professionnel ne peut pas changer d'ambassadeur |
| `Retry-After` | durée restante de la fenêtre, non prolongée par les essais. Redis arrondit à la seconde la plus proche : un essai à l'échéance exacte peut recevoir un dernier 429 (vu avec une fenêtre de 4 s ; sans effet sur 24 h) |
| Redis injoignable | 12 essais lointains en 409, essai proche en 201 : quota ouvert, distance vérifiée |
| 429 et journaux | `{code, message, details: {retry_after}}` ; ni position ni distance, identifiants seulement |

Comptent : les seuls `visit_too_far`. Ne comptent pas : position absente, vitrine sans position ou sans quartier, visite acceptée, rejeu (200 même quota atteint), équipe sur l'inscription d'autrui.

### Problèmes

#### [MAJEUR 1, réduit] La preuve reste déclarative
La position d'une vitrine active est publique et un GPS peut être simulé : limite acceptée par le coordinateur, avec contrôle avant versement. L'équipe ne voit ni la distance ni les refus dans l'admin : suivi BE-067.

#### [MAJEUR 2] Test instable introduit par la tâche
- **Où :** `backend/apps/ambassadors/tests/test_visit_proximity.py`, `test_a_refusal_reveals_neither_the_shop_position_nor_the_distance` (recherche de `"13.6,"` dans `record.__dict__`). Présent depuis 818d7e0 : je ne l'avais pas vu à la première revue.
- **Observé :** le journal d'accès porte `duration_ms` ; une requête de 13,6 ms (ou 113,6, etc.) contient `13.6,` et fait échouer le test. C'est arrivé dans ma suite complète. 1 échec sur 300 exécutions ensuite ; 2 sur 2 en forçant `duration_ms` à 13,6. Le code de production n'est pas en cause.
- **Attendu :** écarter les champs de temps avant la recherche, ou chercher des valeurs qu'un temps ne peut pas produire.
- **Reproduire :** remplacer la durée par `13.6` dans `core/middleware.py:51`, puis `pytest apps/ambassadors/tests/test_visit_proximity.py -k reveals`.
- **Gravité :** à corriger avant fusion de préférence (la CI peut échouer au hasard).

#### [MINEUR A] Un ambassadeur devenu membre de l'équipe peut remettre un badge retiré, et ouvrir sa commission
- **Où :** `backend/apps/ambassadors/services.py`, `record_field_visit`, branche `if _is_team(actor):`.
- **Observé :** visite prouvée, badge retiré par l'équipe (aucune commission à l'activation), compte passé `moderator`, puis : rejeu sans position (action de l'admin), rejeu par l'API depuis l'autre bout du pays, ou nouvelle visite un autre jour avec position proche. Dans les trois cas le badge revient, le retrait est effacé et une commission `due` est créée. Témoin resté ambassadeur : rien.
- **Attendu :** sur sa propre inscription, ne pas lui appliquer la branche « équipe » (ni levée du retrait, ni badge remis).
- **Gravité :** mineure. Il faut qu'un administrateur fasse de cet ambassadeur un membre de l'équipe, lequel a déjà ces pouvoirs sur les inscriptions des autres, et le versement reste manuel. Le handoff §9 ne cite que le rejeu et le badge : la commission et les nouvelles visites sont aussi concernées, et la ligne « comme un ambassadeur » du §5 est incomplète.

#### [MINEUR B] Deux comportements sans test
Restent verts : `Retry-After` remplacé par la durée entière de la fenêtre ; journal des refus `no_position` et `no_location` supprimé.

Mineurs 4, 5 et 6 : ouverts, inchangés.

### Vérifications
| Vérification | Résultat |
|--------------|----------|
| TDD | 10ff17c avant bf55c90 (rouge rejoué : 6 échecs, 160 passés) ; 3e5d421 avant 922ef43 (2 échecs, 167 passés) ; tests de 2fe2d67 sur code déjà correct, prouvés par mutation |
| Suite complète, un passage (`ci_checks.sh tests`) | **6488 passés, 1 échec** (MAJEUR 2), 2 ignorés ; couverture 98,63 %. Le fichier seul : 42 passés. Test absent de `origin/main` |
| Mutations | 12 : 10 tuées, 2 survivantes (MINEUR B) |
| Concurrence | 13 paires × 20 tours, aucun interblocage |
| ruff, format, mypy (583 fichiers), bandit, `makemigrations --check`, contrat OpenAPI | sans erreur |
| Client frontend régénéré, typage | identique, vert |
| `.env.example` | les deux variables du quota y sont, avec les bons défauts |
| Handoff §8 et §9 | requête et chiffres du quota exacts ; réserve du MINEUR A sur le §9 |

Non vérifié : CI GitHub, schemathesis, pip-audit (aucune dépendance modifiée), tests, lint et build du frontend, Playwright, `mutmut`, Redis lent (l'appel au quota se fait sous les verrous de la visite, délai maximal de 2 s).

---

## Validation finale (2026-12-31)

**Commit examiné :** 79d7290 (depuis 16a8bc6 : 2ede0f1, 4daae31, 7cedfe1, 55acc56, fusion a3b3c85, passation)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

### Points de la contre-revue
| Point | Vérification | État |
|-------|--------------|------|
| Majeur 2, test instable | `duration_ms` forcé à 13,6 puis 113,6 : ancien test 2 échecs, nouveau 2 passés ; 9,5 et 9,7 : passés. 150 répétitions des deux cas : 300 passés | corrigé |
| Mineur A, badge remis par un ambassadeur devenu membre de l'équipe | ci-dessous | corrigé |
| Mineur B, `Retry-After` et journal sans test | mes deux mutations échouent (1 et 2 tests) | corrigé |
| Majeur 1 (réduit), preuve déclarative | inchangé | ouvert (BE-067) |

### Correctif du mineur A
Sonde temporaire (12 cas, sur une copie), modérateur, administrateur et superutilisateur, sur leur propre
inscription après retrait du badge : rejeu sans position et de loin, action « visite » de l'admin, nouvelle
visite le lendemain (sans position, loin, sur place), événement d'activation. Dans tous les cas : pas de
badge, retrait conservé, aucune commission.

- Sans retrait : preuve exigée, puis badge et commission sur place, comme un ambassadeur.
- Membre de l'équipe sans profil ambassadeur : visite sans position une vitrine non parrainée et celle
  d'un autre, y lève un retrait et remet le badge (commission due à l'ambassadeur de cette vitrine).
- Il peut retirer son propre badge, mais pas le remettre ensuite. Un rôle d'équipe sans `is_staff` reste
  traité en ambassadeur. Un compte d'équipe ne peut pas recevoir de profil ambassadeur.
- Autres chemins : `record_activation` respecte le retrait ; aucune autre écriture de `field_verified_at`
  qu'à travers `record_field_visit` ; pas d'admin des vitrines. Ordre des verrous inchangé.

### Mutations du correctif (`apps/ambassadors`, sur copie)
| Mutation | Résultat |
|----------|----------|
| `_acts_as_team` revient à `_is_team` | 7 échecs |
| `_is_team` au seul contrôle d'accès ; à la levée du retrait ; à la preuve | 1, 4 et 2 échecs |
| Équipe seulement s'il existe une inscription | 2 échecs |
| Superutilisateur exempté sur sa propre inscription | **survit** (mineur C) |

### Fusion, TDD, automatisme
| Vérification | Résultat |
|--------------|----------|
| Fusion de `origin/main` (BE-062) | arbre identique à la fusion automatique (`git merge-tree`, 69e862e) : aucune retouche manuelle, rien de perdu |
| Contrat OpenAPI ; client TypeScript régénéré | à jour ; identique |
| TDD | 7cedfe1 avant 55acc56 ; rouge rejoué : 5 échecs, 174 passés (chiffres de la passation) ; 2ede0f1 et 4daae31 ne touchent que des tests |
| `apps/ambassadors` | 179 passés |
| `apps/backoffice` ; `referentials` et `shops` (sélection) | 214 passés ; 134 passés |
| Suite complète (journaux fournis, non relancée) | 2735 + 969 + 1324 + 958 + 689 = 6675 passés, 2 ignorés ; 6677 collectés (recompté) ; couverture 99 % relue dans `/tmp/cov.all` du conteneur, les journaux ne la contiennent pas |
| ruff, format, mypy, bandit, migrations | `static.log` sans erreur |

Non vérifié : CI GitHub, schemathesis, pip-audit, tests, lint et build du frontend, Playwright, `mutmut`,
concurrence hors tests de la suite (le correctif ne touche pas aux verrous).

### Restent ouverts
- **[MAJEUR 1, réduit]** Preuve déclarative ; distance et refus invisibles pour l'équipe (BE-067).
- **[MINEUR 4, 5, 6]** Rejeu après minuit, professionnel complice, types de contenu annoncés.
- **[MINEUR C] Superutilisateur sans test.** `backend/apps/ambassadors/tests/test_own_registration.py`, fixture
  `signup` : seul un modérateur est essayé. Observé : remplacer dans `services.py` (`_acts_as_team`)
  `not own` par `(not own or actor.is_superuser)` laisse les 179 tests verts. Attendu : un test échoue.
  Reproduire : cette substitution, puis `pytest apps/ambassadors`. Le code actuel est correct.
- **[MINEUR D] Passation incomplète.** `docs/handoffs/BE-064-a.md` : le §11 s'arrête à 922ef43, le §2 ignore
  `test_own_registration.py`, l'en-tête cite les chiffres de la première revue (2 majeurs, 6 mineurs).
  Les chiffres de la fin du §12 et la ligne du §5 sont exacts.
- **[MINEUR E, antérieur à la tâche] Ses propres commissions.** `services.py`, `mark_commission_paid`,
  `price_commission`, `cancel_commission`, `set_ambassador_active` : un ambassadeur devenu administrateur
  peut marquer payée sa propre commission et réactiver son code (vérifié). Attendu : un autre
  administrateur. Reproduire : `mark_commission_paid(ambassadeur_promu, sa_commission.pk)`. Aucun
  versement réel ; à trancher avec BE-067.
