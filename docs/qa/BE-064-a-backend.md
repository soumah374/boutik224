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
