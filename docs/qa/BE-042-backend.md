# Rapport QA BE-042 – backend

**Date :** 2026-12-30
**Commit examiné :** 82650ba (`feat/BE-042-utilisation-recompenses`), périmètre `git diff feat/BE-063-moderation..HEAD`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

Les deux critères d'acceptation sont remplis : une récompense n'a pu être utilisée qu'une fois dans toutes les salves, et elle expire à 60 jours. L'invariant « coûts débloqués <= solde » tient sans fusion, mais **il est rompu par une fusion après utilisation** (MAJEUR 1), avec perte de points du client. Classé MAJEUR, comme le MAJEUR 1 de BE-041, parce que le chemin demande deux cartes, un programme à points dont l'objectif n'est pas un multiple des points par passage, et une récompense déjà consommée. La correction est courte : la faire avant la fusion de la branche est recommandé.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Utilisation, expiration, messages, m6 à m8 | 78b3540 | 0a7d5aa | oui |
| Cartes inactives | e6e0e1f | 26cee40 | oui |
| Renforts (verrou, annulation, clôture concurrente) | c396d22, 0297c41, 178fa92 | après | tests de renfort |

Échec initial **rejoué** : 78b3540, `apps/loyalty` : 18 échecs, 104 réussites ; e6e0e1f, `test_rewards.py` : 6 échecs, 20 réussites. Le handoff ne donne que des chiffres. Un test de `test_credit.py` change d'attente (une seule récompense après fusion devient deux) : changement voulu (m6). Aucun `skip` ni `xfail`.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/loyalty --cov=apps.loyalty` | 130 passés, 97 % (`tasks.py` 0 %) |
| Suite complète | non relancée | en cours chez le demandeur |
| Lint / format | `ruff check .`, `ruff format --check .` | aucune erreur signalée |
| Typage | `mypy .` | OK (528 fichiers) |
| Sécurité | `bandit -r . -q -c pyproject.toml` | code 0 ; `pip-audit` non lancé |
| Migrations | `makemigrations --check` ; 0003 avec des récompenses en base | aucun changement ; aller, retour et aller conservent les lignes |
| Contrat OpenAPI | `spectacular --validate` comparé à `openapi/schema.yml` | identique |
| Client généré | `openapi-typescript` 7.13.0 comparé à `schema.d.ts` | identique |

Le retour à 0002 est refusé (`IntegrityError`) dès qu'une récompense est `used` : un retour arrière en production demanderait une reprise de données.

## 3. Couverture des critères d'acceptation
| Critère | Test (`test_rewards.py`) | OK |
|---------|--------------------------|----|
| Utilisable une seule fois | `test_a_reward_is_used_once`, `test_two_simultaneous_uses_count_once`, `test_a_reward_cancelled_during_its_use_is_refused` | oui |
| Expirée après 60 jours | `test_a_reward_expires_after_60_days_with_its_stamps`, `test_an_expired_reward_is_refused_even_before_the_task_runs` | oui |
| Carte inactive après 12 mois | `test_stamps_are_lost_after_twelve_months_without_a_visit`, `test_the_inactive_card_of_a_phone_number_is_deleted` | oui |

### Vérifications propres à la revue
- **Tirages sans fusion** (120 tirages de 25 actions, tampons et points : passage, annulation, utilisation, expiration) : aucun solde sous les coûts débloqués, aucune récompense oubliée.
- **Salves concurrentes** (utilisation, expiration, annulations, crédits, suppression du client ou du commerçant : 30 ; avec rattachement et fusion : 30 ; clôture, crédit et suppression : 20) : jamais deux utilisations, aucun interblocage, aucune anomalie de solde. Les `RuntimeError` observées dans les salves de fusion sont des demandes de reprise ; la reprise elle-même n'y a pas été jouée.
- **Ordre des verrous** (compte du pro, carte, récompense) : relu avec la suppression du compte du client et du commerçant ; aucun cycle trouvé. L'utilisation ne verrouille pas le compte du client : une suppression en cours peut laisser débloquer une récompense pour ce compte (lu dans le code ; aucun message ne lui parviendrait).
- **Droits** : tiers 403, anonyme 401, récompense d'une autre boutique 404, `transaction_id` d'une autre boutique : liste vide ; curseurs illisibles 404, `transaction_id` invalide 400. Aucun client nommé ni numéro dans les réponses et les événements.
- **Requêtes** : liste en 2 requêtes pour 1 comme pour 9 lignes ; utilisation : 12.
- **Suppression d'une carte sans compte** : seuls `Credit` et `Reward` la référencent. Rejeu de `transaction.confirmed` : tant que l'empreinte est sur la prestation, une carte est recréée ; après la purge (30 jours par défaut, bien avant les 12 mois) il n'y a plus d'empreinte.
- **Chaîne réelle** : les deux consommateurs sont enregistrés au démarrage, les deux tâches sont dans `app.tasks` et `beat_schedule` et s'exécutent ; `dispatch_event` joué deux fois envoie un seul message par modèle.

## 4. Problèmes

### [MAJEUR] 1. Une fusion après utilisation perd des points et casse l'invariant coûts <= solde
- **Où :** `backend/apps/loyalty/cards.py`, `_merge` (`source.balance // source_per_visit * per_visit`, et `ceil(reward.cost / source_per_visit)`).
- **Observé :** BE-042 crée des soldes qui ne sont plus des multiples des points par passage. La fusion arrondit le solde vers le bas et le coût vers le haut.
  - Objectif 500, 150 points par passage, 4 passages (600), utilisation : reste 100. Fusion avec la carte du compte, **mêmes conditions** : solde **0**.
  - Objectif 5, 2 points par passage, 5 passages, utilisation : solde 5, récompense débloquée de coût 5. Fusion vers une carte à tampons : solde **2**, récompense débloquée de coût **3**.
- **Attendu :** à conditions égales, le solde est repris tel quel ; dans tous les cas, les coûts débloqués restent couverts.
- **Reproduire :** carte par numéro (`visits(..., phone_hash=HASH)`), `use`, puis compte au même numéro avec sa propre carte (`linked_account`) et `link`, comme dans `test_credit.py`.
- **Portée :** étroite (compte au numéro non vérifié au moment d'un passage, ou renuméroté hors OTP).

### [MAJEUR] 2. Une vitrine fermée débloque et annonce de nouvelles récompenses
- **Où :** `backend/apps/loyalty/cards.py:28` (`unlock_reward`), appelé par `reward_services._settle`.
- **Observé :** objectif 3, 6 passages, suppression du compte du commerçant (vitrine `closed`). 61 jours plus tard, `expire_rewards` expire la récompense, en débloque une autre, et le client reçoit « Une récompense vous attend en boutique, valable 60 jours ».
- **Attendu :** aucune récompense ni message pour une vitrine fermée (le crédit, lui, la refuse déjà : `credit_services.py`, `STATE_CLOSED`). Aucun test.
- **Reproduire :** `visits(shop, client, count=6)`, `anonymize_account(shop.owner)`, `freeze_time(+61 j)`, `expire_rewards()`, puis livrer `loyalty.reward_unlocked`.

### [MAJEUR] 3. Les gardes contre le double retrait à l'expiration ne sont pas testées
- **Où :** `backend/apps/loyalty/reward_services.py`, `_expire` et `use_reward`.
- **Observé :** les 130 tests restent verts
  - sans le filtre `status=UNLOCKED` de `_expire` (M05) : une récompense utilisée entre la sélection des identifiants et son traitement passerait « expirée » et son coût serait retiré deux fois ;
  - avec `check_managed_shop` à la place de `lock_managed_shop` dans `use_reward` (M01) : utilisation contre suppression du compte du commerçant.
  Le verrou de carte de `_expire` n'est détecté (M04) que parce qu'un test remplace `lock_card` ; aucune course utilisation/expiration n'est testée.
- **Attendu :** un test `transaction=True` « utilisation pendant l'expiration » (un seul retrait), et un « utilisation pendant la suppression du commerçant ». Le code livré est correct.

### [MINEUR] 1. Autres mutations survivantes
`created_at__lte` de `_inactive_cards` (M07), valeur de `last_visit_at` (passages annulés inclus, ou plus ancien passage : M10, M11), clé de déduplication sans l'identifiant de la récompense (M16 : la deuxième récompense d’un client ne serait jamais annoncée), plancher à zéro du solde dans `_settle` (M06). `tasks.py` n'est exécuté par aucun test.

### [MINEUR] 2. 404 au lieu d'un succès quand une fusion croise l'utilisation
`use_reward` lit `card_id`, puis verrouille une carte que la fusion vient de supprimer : « Ressource introuvable » pour une récompense toujours valable. Un nouvel essai réussit. Observé dans les salves de fusion (`RewardNotFoundError`).

### [MINEUR] 3. Vitrine suspendue ou fermée : le propriétaire remet encore les récompenses
`GET` et `use` répondent 200 dans les deux états, et le client est prévenu. Ni la fiche ni le handoff ne tranchent : à confirmer par l'utilisateur. De même, aucune preuve de la présence du client n'est exigée : le pro peut consommer n'importe quelle récompense de sa liste, et un client sans compte n'en est pas informé.

### [MINEUR] 4. Clôture des cartes inactives plafonnée à 500 par jour
`BATCH = 500`, une exécution quotidienne, triée par `pk`. Au-delà, les empreintes sont gardées plus de 12 mois ; 500 cartes en échec permanent bloqueraient les suivantes (même remarque pour l'expiration, horaire).

### [MINEUR] 5. Test dépendant de l'ordre d'exécution
`test_credit.py::test_crediting_waits_for_the_deletion_of_the_client[False]` échoue avec `pytest -p no:randomly apps/loyalty/tests/test_rewards.py apps/loyalty/tests/test_credit.py` (1 échec, 70 réussites) : la séquence de `UserFactory` (`+224622%06d`) atteint le numéro fixe `PHONE = +224622000111`. Passe dans l'ordre du dossier. Tout test ajouté plus tôt peut le déclencher. Choisir un numéro hors de la séquence.

### [MINEUR] 6. Handoff incomplet
Pas de sortie de l'échec initial ni du résultat vert, de la couverture ou du lint.

## 5. Choix du développeur
- **Une récompense expirée emporte son coût :** justifié (sinon l'expiration serait sans effet au passage suivant).
- **Client non prévenu avant une perte :** acceptable pour le MVP, aucun critère ne l'exige ; à soumettre à l'utilisateur, avec un rappel possible en BE-043.
- **m6, m7, m8 de BE-041 :** traités et testés (mutations M13, M14, M15 détectées), sous réserve du MAJEUR 1.

## 6. Tâches de suivi proposées
- BE-042-a : MAJEUR 1 à 3, MINEUR 1, 2 et 5.
- À trancher par l'utilisateur : MINEUR 3, avertissement avant perte.
- BE-043 : indiquer la boutique dans les messages de récompense.

## Non vérifié
- Suite complète, `pip-audit`, schemathesis, recette avec RabbitMQ, un vrai worker et `beat`.
- Tests et lint du frontend (seul le client généré a été comparé).
- `mutmut` non lancé : 18 mutations manuelles.
- Migration sur un gros volume (index créé sans `CONCURRENTLY`).
- Interblocages : relecture et salves, pas de preuve exhaustive.

## Validation finale (2026-12-30)
**Commit examiné :** 842c3deb017fcdfd9592b4dd607f94553fc791ba (corrections ff13c6c puis 8b27575, `main` intégré). Périmètre : `git diff 82650ba..HEAD -- backend/apps/loyalty backend/config docs/handoffs/BE-042.md`.
**VERDICT : APPROUVÉ** – 0 BLOQUANT · 0 MAJEUR · 3 MINEUR restants. Remplace le décompte de tête.

- **Corrigés :** MAJEUR 1 à 3, MINEUR 2, 4 et 5. MINEUR 1 en grande partie.
- **TDD :** rouge rejoué sur ff13c6c (`test_rewards.py`) : 4 échecs, 33 réussites, comme annoncé.
- **Vert :** `apps/loyalty` 141 passés, couverture 98 % ; `ruff check`, `ruff format --check`, `mypy`, `bandit` (module `loyalty`) et `makemigrations --check` sans erreur ; schéma OpenAPI identique. L'ordre `test_rewards.py` puis `test_credit.py` passe (82 passés).
- **Invariant strict « coûts débloqués <= solde » :** 240 tirages (tampons, points, objectifs non multiples, changement de programme ; utilisation, expiration et annulation avant et après fusion), 231 fusions, environ 2 000 actions après fusion : aucune violation, aucune perte à la fusion, points repris tels quels à conditions égales.
- **Arrondi supérieur :** le client gagne toujours moins d'un passage par carte fusionnée (maximum mesuré : 0,86). Cas extrême reproduit : il reste 1 point sur 150, il devient un tampon entier ; avec un objectif de 2, le passage suivant débloque la récompense. Une carte de compte n'est jamais la source d'une fusion, le gain ne se répète donc pas. Conséquence assumée de la règle, pas un défaut.
- **Vitrine fermée :** l'état `closed` est définitif ; aucune récompense ni message après fermeture.
- **Concurrence :** salves rejouées (30 utilisation, expiration, annulation, crédit et suppression ; 30 avec fusion ; 20 de clôture) : aucune double utilisation, aucun interblocage, aucune violation. L'utilisation croisée avec une fusion ne répond plus 404.
- **Mutations (12) :** détectées : M01, M05, M07, M11, M16, fusion à conditions égales, arrondi inférieur, vitrine fermée, relecture après fusion. Survivantes : M06 (plancher de `_settle`) et le retrait de `max(..., due)` dans `_merge`, deux gardes inatteignables tant que l'invariant tient ; M10 (voir ci-dessous).

### MINEUR restants
- **Ancien MINEUR 1 (reste) :** `last_visit_at` peut inclure un passage annulé sans qu'un test le voie (`reward_services.usable_rewards`, filtre `withdrawn_at=None`).
- **Ancien MINEUR 3 :** vitrine suspendue ou fermée, le propriétaire remet encore les récompenses, et aucune preuve de la présence du client n'est exigée. À trancher par l'utilisateur.
- **Ancien MINEUR 6 (partiel) :** la section 6 du handoff donne le rouge, toujours pas le résultat vert, la couverture ni le lint.

### Non vérifié
Suite complète (lancée par le demandeur), `pip-audit`, schemathesis, RabbitMQ avec un vrai worker et `beat`, frontend, reprise des `RuntimeError` « à rejouer » dans les salves de fusion.
