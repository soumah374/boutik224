# Rapport QA BE-041 – backend

**Date :** 2026-12-30
**Commit examiné :** c0654f0 (`feat/BE-041-credit-automatique`), périmètre `git diff 017d14e..HEAD`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

Les critères d'acceptation sont remplis et le solde final ne dépend pas de l'ordre des événements sur les scénarios essayés. Les trois MAJEUR portent sur un cas de fusion qui fait perdre une récompense, et sur des gardes livrées sans test.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Crédit, déblocage, annulation, fusion | 9538c28 | 5120e1c | oui |
| Numéro non vérifié, retraits simultanés | 3673ea6 (après `feat`, ajouté pour des mutations survivantes) | 5120e1c | tests de renfort |

Preuve d'échec initial : **rejouée** sur 9538c28, `test_credit.py` donne 26 échecs et 5 réussites, comme annoncé. Le handoff n'en donne que les chiffres (MINEUR 4).

Entre le rouge et le vert, `test_credit.py` change seulement l'aide `visit` (dates) et le nom d'un argument ; les assertions ne changent pas. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/loyalty apps/trust --cov=apps.loyalty --cov=apps.trust.services` | 334 passés ; total 96 % (`credit_services` 89 %, `cards` 97 %) |
| Suite complète | non relancée | résultat du développeur : 5 894 passés, 2 ignorés |
| Lint / format | `ruff check` et `ruff format --check` sur `loyalty` et `trust` | OK |
| Typage | `mypy apps/loyalty apps/trust` | OK (62 fichiers) |
| Sécurité | `bandit -r . -q -c pyproject.toml` | code 0 ; `pip-audit` non relancé |
| Migrations | `makemigrations --check --dry-run` | aucun changement ; `loyalty/0002` crée deux tables, sans reprise de données |
| Contrat OpenAPI | `git diff 017d14e..HEAD -- openapi` | inchangé, aucune route ajoutée ; schemathesis sans objet |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre (`test_credit.py`) | OK |
|---------|---------------------------------------|----|
| Une prestation confirmée crédite une fois | `test_the_same_event_received_twice_credits_once`, `test_simultaneous_visits_are_all_counted_and_unlock_once`, contrainte unique sur `Credit.transaction` | oui |
| Récompense débloquée à l'objectif | `test_the_goal_unlocks_one_reward_and_announces_it` | oui (sauf après fusion, MAJEUR 1 et 3) |
| Une annulation retire le crédit | `test_an_accepted_dispute_removes_the_credit`, `test_a_cancellation_received_before_the_confirmation` | oui |
| Cartes séparées par boutique | `test_cards_are_separate_between_shops` | oui |

### Vérifications propres à la revue
- **Vraie chaîne** (`confirm_by_code`, `attach_client`, `decide_dispute`, relais de l'outbox, `dispatch_event`) : 150 entrelacements aléatoires d'actions et de livraisons désordonnées, avec répétitions, donnent tous le même état (une carte de compte, solde 2, une récompense débloquée, 2 crédits), sans échec conservé.
- **Concurrence** : 40 salves où tous les événements restants sont livrés deux fois en parallèle : même état final, aucune erreur ni interblocage observé.
- **Deux `RuntimeError` « à rejouer »** : provoquées toutes les deux ; l'échec est conservé (`retrying`), un essai est planifié, son exécution aboutit (`resolved`) sans perte.
- **Ordre des verrous** (compte, prestation, programme, carte) : relu avec la suppression du client et du commerçant, l'arrêt et la modification du programme, `attach_client` et `decide_dispute`. `adopt_phone_cards` prend des verrous de carte avant `open_card`, mais celui-ci ne verrouille alors pas le programme (la carte existe). Aucun cycle trouvé.
- **Vie privée** : `loyalty.reward_unlocked` ne porte que des identifiants ; les messages des deux `RuntimeError` n'en portent aucun ; à la suppression du compte, l'empreinte des cartes est retirée.
- **Coût** : 19 requêtes au premier crédit, 15 à 17 ensuite, 9 pour un retrait ; suppression d'un compte : 38 requêtes avec une carte à fusionner, 128 avec dix (environ 10 par fusion). Acceptable.
- **Mutations** (15, sur `loyalty` et le service de `trust`) : détectées : M3 (compte supprimé), M9, M10 (verrou du compte), M11 (verrou de la prestation), M12 (verrou de la carte). Survivantes : M1, M2, M4, M5, M6, M7, M8, M15 (voir ci-dessous) ; M13 (`credit.amount` au lieu de `current.amount`) et M14 (`FOR UPDATE` au lieu de `NO KEY UPDATE`) sans effet observable sur le résultat.

## 4. Problèmes

### [MAJEUR] 1. La fusion de deux cartes peut annuler une récompense déjà débloquée et annoncée
- **Où :** `backend/apps/loyalty/cards.py:79` (`_cancel(source)` dans `_merge`), puis `refresh_reward` sur la carte du compte.
- **Observé :** carte par numéro, objectif 3, 3 passages : récompense débloquée. Le commerçant passe l'objectif à 8. Le compte, au numéro pas encore vérifié, a sa propre carte (1 passage, nouvelles conditions). Après vérification et fusion : solde 4, récompense `cancelled`, plus aucune débloquée, sans qu'aucune prestation n'ait été annulée. Même mécanisme après un changement tampons/points.
- **Attendu :** une récompense débloquée reste acquise, sous ses conditions (`Reward.version`). Le handoff affirme d'ailleurs « Une seule récompense débloquée est gardée » : ici aucune ne l'est.
- **Portée :** étroite. L'OTP crée des comptes vérifiés et rattache dans la même transaction, et un compte vérifié reprend la carte du numéro avant d'ouvrir la sienne. Il faut deux cartes, donc un compte au numéro non vérifié ou renuméroté hors du parcours OTP (administration, reprise de données). La visite du compte a été créée directement en base pour la reproduction. D'où MAJEUR et non BLOQUANT ; à traiter avant que BE-042 permette d'utiliser les récompenses.
- **Reproduire :** `open_card` et 3 crédits par empreinte (objectif 3) ; `update_program(goal=8)` ; compte non vérifié avec une visite créditée ; vérifier le numéro, `attach_client`, livrer `transaction.client_linked`.

### [MAJEUR] 2. Les gardes de rejeu et le verrou par numéro ne sont protégés par aucun test
- **Où :** `backend/apps/loyalty/credit_services.py:27`, `:41-42`, `:83`.
- **Observé :** les tests restent verts avec `if False:` à la ligne 41 (M1), avec `return` à la place de la `RuntimeError` de la ligne 83 (M2), et avec `return None` à la ligne 27 (M15). La ligne 83 n'est exécutée par aucun test. Avec M2, un retrait qui croise une fusion est marqué traité et le crédit d'une prestation annulée reste : c'est la perte que cette garde évite.
- **Attendu :** un test `transaction=True` pour chacune des deux courses : `link_client` gardé ouvert pendant la livraison de `transaction.cancelled`, et `attach_client` gardé ouvert pendant celle de `transaction.confirmed`, en passant par `dispatch_event` pour vérifier la reprise. Le code livré passe les deux.
- **Reproduire :** `sed 's/raise RuntimeError("Carte fusionnée.*$/return/'` sur `credit_services.py`, puis `pytest apps/loyalty` (vert).

### [MAJEUR] 3. `link_client` n'est presque pas protégé
- **Où :** `backend/apps/loyalty/credit_services.py:99-102` et `:63`.
- **Observé :** survivent : retrait de `refresh_reward` après le rattachement (M8 : une fusion qui atteint l'objectif ne débloque alors rien, ce qui touche un critère d'acceptation) ; retrait de `shop_id` au rattachement (M7) ou au crédit (M6 : des cartes d'autres vitrines sont fusionnées sans que leur récompense soit accordée) ; retrait du contrôle « numéro vérifié » dans `link_client` (M4 ; seul celui du crédit est testé).
- **Attendu :** tests : fusion par `client_linked` qui atteint l'objectif (récompense et annonce) ; cartes par numéro dans deux vitrines, seule celle de la prestation est traitée ; `client_linked` pour un compte non vérifié.
- **Reproduire :** appliquer l'une de ces mutations, puis `pytest apps/loyalty` (vert).

### [MINEUR] 1. Une annulation peut débloquer une récompense pour un compte supprimé
- **Où :** `backend/apps/loyalty/credit_services.py:89`, `cards.py`, `refresh_reward`.
- **Observé :** la suppression du compte fusionne les cartes sans accorder de récompense. Si le solde fusionné dépasse l'objectif, l'annulation suivante d'une prestation crée une récompense et publie `loyalty.reward_unlocked` avec le `client_id` du compte supprimé (solde 3, objectif 3, reproduit).
- **Attendu :** aucune nouvelle récompense lors d'un retrait, ou au moins pas pour un compte anonymisé ; BE-043 ne doit rien lui envoyer.

### [MINEUR] 2. La fusion peut annoncer deux fois la même récompense (lu dans le code, non exécuté)
- **Où :** `backend/apps/loyalty/cards.py:79-80`.
- **Observé :** si seule la carte par numéro a une récompense et que la carte fusionnée atteint l'objectif, l'ancienne passe `cancelled` (avec `cancelled_at`, sans annulation réelle) et une nouvelle est créée, avec un second `loyalty.reward_unlocked`.
- **Attendu :** déplacer la récompense débloquée au lieu de la remplacer ; sinon BE-043 enverra deux messages.

### [MINEUR] 3. La carte par numéro n'est pas toujours reprise à la création du compte (lu dans le code)
- **Où :** `backend/apps/trust/services.py`, `attach_client` et `expire_transactions`.
- **Observé :** `transaction.client_linked` n'est publié que pour les prestations dont l'empreinte existe encore (30 jours par défaut). Un compte créé ensuite ne reprend sa carte qu'à son passage suivant dans la vitrine. La carte, elle, garde l'empreinte sans limite : un numéro réattribué reprend les tampons de l'ancien titulaire.
- **Attendu :** reprise des cartes par numéro à la vérification du compte ; durée de conservation (inactivité de 12 mois, BE-042).

### [MINEUR] 4. Handoff incomplet
- Ni sortie de l'échec initial ni résultat vert (« voir le rapport QA »).
- Les suites de BE-040 restées ouvertes omettent le MAJEUR 2 (verrou du compte dans les écritures du programme) et le MINEUR 2 (caractères de contrôle dans la récompense), non traités ici.

### [MINEUR] 5. Plancher à zéro du solde sans test
- **Où :** `backend/apps/loyalty/credit_services.py:87`.
- **Observé :** retirer `Greatest(..., 0)` laisse les tests verts (M5). Sans effet tant que BE-042 ne remet pas le solde à zéro.

## 5. Tâches de suivi proposées
- BE-041-a : MAJEUR 1 (conserver la récompense à la fusion), tests des MAJEUR 2 et 3, MINEUR 1 et 2.
- BE-042 : MINEUR 3 (conservation de l'empreinte) et 5 (annulation après remise à zéro).
- BE-043 : ne rien envoyer à un compte supprimé ; supporter une annonce répétée.

## Non vérifié
- Suite complète, `pip-audit`, schemathesis, recette sur la pile avec RabbitMQ et un vrai worker (la chaîne a été jouée par `dispatch_event.apply`, les reprises interceptées puis exécutées à la main).
- Ordre de déploiement (worker avant l'API) et migration sur une base remplie.
- Interblocages : relecture et salves ciblées, pas de preuve exhaustive.

## Validation finale (2026-12-30)
**Commit examiné :** 87de58f. **VERDICT : APPROUVÉ** – 0 BLOQUANT · 0 MAJEUR · 4 MINEUR restants. Remplace le décompte de tête.

- **Corrigés :** MAJEUR 1 à 3, MINEUR 1, 2, 4 et 5. La reproduction du MAJEUR 1 garde la récompense (`unlocked`). Rouge rejoué sur 6d0e308 : 3 échecs, 100 réussites ; vert : `apps/loyalty` 103 passés ; ruff, mypy et `makemigrations --check` sans erreur.
- **Vraie chaîne :** 150 entrelacements et 40 salves concurrentes rejoués, même état final, aucun échec conservé. 220 tirages de fusion (tampons et points, changement de programme, annulations avant et après) : solde toujours égal aux crédits vivants, aucune récompense débloquée au-delà du solde, aucune perdue à la fusion elle-même.
- **Mutations :** M1, M2, M4, M5, M6, M7, M8 et M15 détectées, ainsi que quatre mutants sur le coût (non converti, source toujours gardée, seuil `>=`, seuil sur l'objectif).
- **MINEUR restants :**
  - MINEUR 3 ci-dessus (carte par numéro reprise au passage suivant, empreinte sans durée de conservation).
  - MINEUR 6 (`cards.py`, `_merge`) : quand les deux cartes ont une récompense, celle de la source est abandonnée même si elle coûtait moins. Reproduit : objectif 3 puis 8, fusion, 4 annulations des passages du compte : solde 7, plus aucune récompense, alors que les 3 passages qui avaient gagné la première restent valides. Suppose un compte au numéro non vérifié et les deux cartes à l'objectif.
  - MINEUR 7 (`cards.py`, `cancel_unearned_reward`) : après une fusion, si la récompense reprise coûte plus que l'objectif de la carte, son annulation peut laisser un solde au moins égal à l'objectif sans récompense ; elle ne revient qu'au passage suivant (3 tirages sur 220).
  - MINEUR 8 (`cards.py`, `_merge`) : remplacer `ceil` par une division entière laisse les 103 tests verts. Ajouter un cas dont l'objectif n'est pas un multiple des points par passage.
- **Pour BE-042 :** à l'utilisation, retirer `Reward.cost` (dans l'unité de la carte), pas `version.goal` ; traiter les MINEUR 6 et 7.
- **Non vérifié :** suite complète (en cours chez le développeur), RabbitMQ et worker réel.
