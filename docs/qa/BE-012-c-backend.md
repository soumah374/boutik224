# Rapport QA BE-012-c – backend (avec revue de sécurité)

**Date :** 2026-12-30 (première revue)
**Commit examiné :** 27d14d7 (branche `fix/BE-012-c-quotas-otp`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 8

Les trois critères de la fiche sont tenus. Un tiers disposant d'une seule adresse ne ferme plus la journée d'un numéro, les essais sur le code SMS sont bornés à 60 par fenêtre de 24 h, et les quotas restent fermés sans Redis. Le MAJEUR porte sur un effet nouveau du plafond journalier : les pannes d'envoi de la plateforme le consomment.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Quotas par numéro et adresse, par numéro, par quart d'heure et par jour ; remboursement | 64b9230 | 27d14d7 | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Rejeu sur 64b9230 (`test_otp_number_quotas.py`, `test_otp_quota_alert.py`, `test_otp_request_api.py`) : `14 failed, 45 passed`, comme au handoff.

Tests retiré et modifiés : **justifiés**. `test_phone_quota_applies_regardless_of_ip` exigeait le blocage que la fiche supprime ; `test_one_number_accepts_nine_requests_per_window_from_all_addresses` garde la propriété « quota toutes adresses confondues ». Les changements d'étiquette (`otp_phone` vers `otp_phone_ip`) et de réglage suivent le quota le plus étroit. Aucun `skip` ni assertion affaiblie.

Mutations (copie jetable, 4 fichiers de tests) : 16 mutants, 12 tués, 4 survivants. Deux sans effet observable en usage séquentiel (rembourser aussi le quota qui refuse ; fenêtre passée à `refund`), un sur l'ordre des quotas (voir MINEUR 6), un réel : voir MINEUR 6. `mutmut` non lancé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests `accounts` avec couverture | `pytest apps/accounts --cov` | 774 passés ; `services.py` 99 % (lignes manquées hors du diff) ; `request_quota.py` non listé comme incomplet |
| Tests `core` | `pytest apps/core` | 2704 passés, 2 ignorés (limite déclarée des logs) |
| Suite complète | lancée par le demandeur | 5342 passés, 2 ignorés (non relancée) |
| Couverture globale ≥ 90 % | CI | **non mesurée** ici |
| Lint / format / typage | `ruff check`, `ruff format --check`, `mypy .` | sans erreur (473 fichiers) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Sécurité | bandit (demandeur) | sans erreur ; `pip-audit` non lancé (dépendances inchangées) |
| Contrat OpenAPI | schéma (demandeur) ; client TypeScript régénéré dans le brouillon | schéma à jour ; `schema.d.ts` identique |
| schemathesis, Playwright, Lighthouse, tests frontend | non lancés | seul un commentaire du client généré change |
| Fusion avec `origin/main` (BE-046 fusionnée depuis) | `git merge-tree` | voir § 6 |

## 3. Couverture des critères d'acceptation
| Critère | Test (`test_otp_number_quotas.py`) | OK |
|---------|------------------------------------|----|
| Une seule adresse n'empêche plus le titulaire de demander depuis la sienne | `test_a_third_party_does_not_block_the_owner`, `test_a_single_address_never_uses_up_the_day_of_a_number` | oui (réserve : MINEUR 2) |
| Essais par jour et par numéro bornés et testés | `test_the_guesses_on_one_number_are_bounded_per_day` | oui |
| Coût en SMS borné par numéro et par jour ; fermé sans Redis | `test_one_number_accepts_twenty_requests_per_day`, `test_redis_failing_between_two_quotas_sends_nothing` | oui |

**Le plafond ajouté (10 par jour, par numéro et par adresse) est justifié et nécessaire.** Sans lui, une adresse (10 demandes par heure) atteint les 20 du jour en deux heures environ, contre le critère 1 ; le retirer fait échouer 2 tests. Coût : un titulaire est limité à 10 codes par jour depuis une même adresse, avec le code de l'équipe en secours.

## 4. Revue de sécurité

### 4.1 Scénarios d'origine rejoués
| Scénario | Résultat |
|----------|----------|
| Une adresse, 3 demandes puis acharnement | titulaire servi (202) |
| Une adresse, toute une journée | 10 SMS au plus ; titulaire servi |
| Adresse neuve à chaque demande, 5 jours | 100 SMS, 20 au plus par 24 h glissantes dans ce déroulé ; 40 au plus à cheval sur deux périodes (limite déclarée), soit 120 essais |
| Même numéro sous 6 écritures (dont chiffres arabo-indiens) | un seul quota |
| IPv4 mappée en IPv6, même `/64` | un seul quota |
| `X-Forwarded-For` forgé à gauche | ignoré |

Probabilité de trouver un code SMS : 60 x 10^-6 par jour et par numéro, environ 2,2 % par an (27 % avant).

### 4.2 Remboursement, sur Redis 7 réel et threads
- 30 rafales de 200 demandes simultanées, 200 adresses : exactement 9 acceptées à chaque fois ; aucun compteur négatif ni sans expiration.
- 6 fenêtres de 100 demandes simultanées : exactement 20 acceptées sur le jour. Le compteur journalier par numéro est le dernier de la chaîne : il n'est jamais remboursé, le plafond ne peut pas être dépassé par ce biais.
- 32 threads pendant 8 s, fenêtres de 1 s : 72 acceptées (8 x 9), aucune anomalie.
- Remboursement après expiration : la clé vaut 0 avec une expiration. Pas de compteur négatif.
- Remboursement retardé au-delà de la fin de fenêtre : voir MINEUR 4.
- Redis en panne au remboursement : 503, aucun SMS, les compteurs restent (échec fermé).

### 4.3 Fuites
- Ni numéro ni IP en clair dans les clés (vérifié sur Redis réel), les étiquettes de métrique ou le journal `quota_reached`.
- Aucune lecture de la base à la demande : réponses identiques que le compte existe ou non.
- `Retry-After` : voir MINEUR 3.
- `verify_quota`, la vérification et le code donné par l'équipe ne sont pas touchés par le diff.

## 5. Problèmes

### [MAJEUR] 1. Les pannes d'envoi consomment le plafond du jour et enferment le titulaire près de 24 h
- **Où :** `backend/apps/accounts/services.py:135-153` (quotas comptés, jamais rendus si la mise en file échoue) ; même effet quand le fournisseur SMS échoue dans le worker (`abandon_otp_sms`).
- **Observé :** broker en panne, 10 demandes répondent 503 sans aucun SMS ; la panne finie, le titulaire reçoit 429 avec `Retry-After: 82796` (23 h). Avant ce correctif, l'attente était de 15 min au plus.
- **Attendu :** une défaillance de la plateforme ne prive pas un titulaire de connexion pendant une journée ; les quotas du numéro sont rendus quand aucun SMS n'a pu partir (au moins à l'échec synchrone de la mise en file), ou le risque est accepté explicitement.
- **Reproduire :** faire lever `services._enqueue_otp_sms`, demander 3 fois par quart d'heure pendant 4 quarts d'heure sous `freeze_time`, rétablir, redemander.
- **Gravité :** non bloquant (aucun critère violé, code de l'équipe en secours). À traiter avant l'ouverture au public. Attention : rendre le quota après un échec du fournisseur touche à la borne de coût.

### [MINEUR] 1. Le frontend affiche « Réessayez dans 1440 minutes »
- **Où :** `frontend/src/api/errors.ts:84-89` et `:126`.
- **Observé :** `waitText` ne connaît que secondes et minutes (lecture du code, non exécuté). Le bouton est borné à 1 h par `smsGuard`, mais pas le message : les deux se contredisent. Le § 5 du handoff ne mentionne que le bouton. L'indice « code de l'équipe » s'affiche bien sur `PhoneStep`.
- **Attendu :** durée en heures (« dans environ 23 heures ») et renvoi au code de l'équipe.

### [MINEUR] 2. Fenêtres décalées : une adresse peut prendre 19 des 20 demandes d'un « jour »
- **Où :** `backend/apps/accounts/request_quota.py:42-55` (deux périodes de 24 h non alignées).
- **Observé :** titulaire à h0 et h30, attaquant à h12 puis 9 demandes à h34 et 10 à h36 : 19 acceptées dans la période du titulaire, qui reçoit 429 à h37 avec `Retry-After: 60600` après **une** demande ce jour-là.
- **Attendu :** une seule adresse ne prend pas plus de 10 des 20.
- Conditions très particulières : l'attaquant doit connaître à peu près les heures du titulaire. Non bloquant.

### [MINEUR] 3. `Retry-After` journalier révèle l'activité d'un numéro
- **Observé :** un tiers qui remplit le quota (plusieurs adresses) obtient 19 acceptations au lieu de 20 et `Retry-After: 66598`, donc l'heure de la première demande du titulaire (5 h 30 plus tôt) et le nombre de ses demandes. Avant : la même chose sur 15 min.
- **Coût :** il faut envoyer les SMS au numéro visé, donc l'attaque est visible. Acceptable, à connaître.
- Lié : le quota le plus étroit répond le premier. Il peut annoncer 15 min alors que la journée est aussi épuisée.

### [MINEUR] 4. Un remboursement tardif peut décompter la fenêtre suivante
- **Où :** `backend/apps/core/rate_limit.py:41-49`, appelé par `services.py:99-102`.
- **Observé :** si la fenêtre de 15 min s'achève entre le comptage et le remboursement et qu'une autre a commencé, celle-ci accepte une demande de plus (3 pour une limite de 2 dans l'essai, avec 1,2 s de retard provoqué).
- **Portée :** course de l'ordre de la milliseconde, et le plafond du jour reste exact. Négligeable.

### [MINEUR] 5. Une demande refusée laisse des clés à 0 qui ouvrent la période
- **Observé :** après refus, `phone-ip` (15 min) et `phone-ip-day` (24 h) restent à 0 avec leur durée entière ; une clé de 24 h par couple numéro et adresse, même sans SMS. Volume borné par le quota de 10 par heure et par adresse.
- **Attendu :** supprimer la clé quand le remboursement la ramène à 0, ou accepter.

### [MINEUR] 6. Règles sans test
- Ne rembourser que le premier quota (`passed[:1]`) ne fait échouer aucun test : rien ne vérifie qu'un refus causé par autrui n'entame pas le quota **journalier** par adresse.
- Inverser l'ordre des quotas ne fait échouer aucun test (ni l'ordre ni le `Retry-After` du plus étroit ne sont vérifiés).

### [MINEUR] 7. Réglages non contrôlés au démarrage
- **Où :** `backend/config/settings/base.py:154-158`.
- **Observé :** `OTP_PHONE_LIMIT=3` hérité, `OTP_PHONE_IP_DAILY_LIMIT >= OTP_PHONE_DAILY_LIMIT` ou une valeur nulle annulent les critères sans alerte. `.env.example` et le handoff signalent le cas `3` ; `compose.yaml` ne pose aucune de ces variables.
- **Attendu :** contrôle de cohérence dans `prod_checks.py`.

### [MINEUR] 8. Portée réelle de « plusieurs adresses »
- **Observé :** une IPv4 et une IPv6 (une seule connexion à double pile) suffisent à épuiser les 20 du jour (`Retry-After: 81895`) ; de même 7 `/64` d'un même abonné.
- La contrepartie « plusieurs adresses » a été acceptée, mais elle coûte très peu. À porter à la connaissance du responsable du projet. Un voisin derrière la même adresse (CGNAT) partage aussi le quota du titulaire (limite déclarée).

## 6. Fusion
`git merge-tree` de HEAD avec `origin/main` : sans conflit ; `origin/main` n'a rien changé dans `apps/accounts` ni `core/rate_limit.py` depuis la base commune. La suite n'a pas été lancée sur le résultat fusionné.

## 7. Tâches de suivi proposées
- Rendre les quotas du numéro quand aucun SMS n'a pu partir (MAJEUR 1).
- Frontend : durées longues en heures (MINEUR 1).
- Tests et contrôle des réglages (MINEURS 6 et 7).
- Règle d'alerte sur `boutik_quota_reached_total` (`otp_phone`, `otp_phone_daily`), annoncée au handoff et non écrite ; revoir la requête d'exemple de `docs/handoffs/BE-011-a.md`, dont l'étiquette `otp_phone` change de sens.

## 8. Non vérifié
Couverture globale, suite complète (relancée par le demandeur seulement), schemathesis, Playwright, Lighthouse, tests frontend, `mutmut`, `pip-audit`, comportement derrière un vrai proxy, persistance et politique d'éviction du Redis de production (un redémarrage sans persistance remettrait les quotas journaliers à zéro), envoi réel de SMS, `docs/specs` (absent).
