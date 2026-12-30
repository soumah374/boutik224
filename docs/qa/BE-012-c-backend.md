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

## Contre-revue (2026-12-30)

**Commit examiné :** 8286750 (correctif ffe5d61, `origin/main` 47d395c intégré)
**VERDICT : APPROUVÉ**
Ouverts après contre-revue : BLOQUANT 0 · MAJEUR 2 · MINEUR 10

Le MAJEUR 1 est corrigé pour les deux cas relevés (broker en panne, fournisseur en échec) et le MINEUR 1 est clos. Le correctif ouvre en contrepartie un cas où les plafonds du jour ne s'appliquent plus (MAJEUR 2). La phrase du § 4.2 sur le plafond journalier impossible à dépasser ne vaut plus dans ce cas.

### Vérifications
| Point | Résultat |
|-------|----------|
| TDD | e187ff7 (`test`) avant ffe5d61 (`fix`). Tests finaux sur le code de 27d14d7 : 3 échecs attendus (`outage[broker]`, `outage[provider]`, `only_once`), 15 passés. Front : 3 échecs sur l'ancien `errors.ts` (« 1440 minutes »), 13 passés en tête |
| Tests `accounts` en tête | 779 passés. Suite complète, lint, typage, bandit, schéma et migrations : résultats du développeur, non relancés |
| Ordre suppression puis remboursement | respecté dans le code (`_discard_undelivered`) |
| Une seule fois | 200 abandons simultanés sur Redis 7 réel : un seul remboursement par plafond du jour ; quarts d'heure inchangés |
| Remboursement provoqué par un tiers | aucun moyen direct trouvé : panne de file, le tiers n'a pas d'identifiant et le code est supprimé ; échec du fournisseur, il ne le choisit pas. Voir MAJEUR 2 en fournisseur dégradé |
| Ancien worker, nouveau message | code de `origin/main` exécuté avec un jeton portant `a` : envoi et abandon corrects |
| Nouveau worker, ancien message | code supprimé, rien rendu (testé) |
| Données personnelles | l'empreinte HMAC de l'adresse est dans le jeton chiffré ; ni numéro ni IP en clair dans Redis ou les journaux |
| Redis en panne au remboursement | 503 sur le chemin synchrone ; la demande reste comptée (échec fermé) ; le marqueur est posé, le remboursement est donc perdu |
| Attente en heures | 3600 s « 60 minutes », 3601 s « 2 heures », 82796 s « 23 heures ». `errors.test.ts` seul relancé ; les 1447 tests sont une affirmation du développeur |
| Mutations du correctif | 6 mutants : 4 tués, 2 survivants (marqueur unique, ordre suppression puis remboursement) |

### [MAJEUR] 2. Fournisseur dégradé : les plafonds du jour ne s'appliquent plus
- **Où :** `backend/apps/accounts/services.py:223-245`, `request_quota.py:65-76` (tout échec final est remboursé, y compris un délai dépassé, sans limite par jour).
- **Observé :** fournisseur simulé qui reçoit le SMS puis dépasse le délai de réponse, adresses variées, 24 h : **864 codes, 2 592 SMS remis, 2 592 essais sur les codes**, compteur du jour revenu à zéro. Avant le correctif : 20 codes, 60 SMS, 60 essais. Les essais se font pendant les nouvelles tentatives (5 s puis 10 s), avant la suppression du code : le commentaire « plus rien n'est à deviner » ne couvre pas les essais déjà faits.
- **Attendu :** le nombre de remboursements est borné, ou seuls les échecs certains sont remboursés.
- **Portée :** exige une panne ou une lenteur du fournisseur, qu'un tiers ne provoque pas. Il reste la borne du quart d'heure (9 demandes), soit environ 0,26 % de chances par jour et par numéro tant que la panne dure. Au moins 4 adresses nécessaires (10 demandes par heure et par adresse).
- **Reproduire :** faire lever `SmsTemporaryError` à `services.send_sms` après avoir noté le message ; par fenêtre : demander, livrer 3 fois, essayer 3 codes faux, `abandon_otp_sms`.
- **Correction la plus simple :** plafonner les remboursements par numéro et par jour (par exemple 20, soit 40 codes au plus). Sinon, ne pas rembourser un délai dépassé.

### [MAJEUR] 3. « Une seule fois » n'est pas testé
- **Où :** `backend/apps/accounts/tests/test_otp_number_quotas.py`, `test_an_undelivered_code_is_given_back_only_once`.
- **Observé :** le marqueur `otp:refunded:` neutralisé, les 88 tests des trois fichiers visés restent verts. Le 429 attendu vient du quota de 3 par quart d'heure, pas du plafond du jour.
- **Attendu :** avancer l'horloge d'un quart d'heure (`clock.tick(WINDOW)`) après les abandons. Vérifié dans la copie : passe sur le code actuel, échoue sur le mutant.
- Le code lui-même est correct.

### Nouveaux MINEURS
- **9. Panne du worker ou file en retard :** le message expire avec le code, `deliver_otp_sms` rend `STALE` sans rembourser. Rejoué : 10 demandes en 202 sans SMS, puis 429 avec `Retry-After: 82796`. Reste du MAJEUR 1, non couvert par le handoff.
- **10. Identifiant de demande en clair dans Redis :** la clé `otp:refunded:<challenge_id>` (24 h) le contient ; ailleurs seule son empreinte est stockée. Le code est déjà supprimé, donc sans usage possible.
- **11. Détails du remboursement :** l'ordre suppression puis remboursement n'est pas testé ; un échec du seul remboursement est journalisé `otp_discard_failed` ; l'abandon par limite de redélivrance rembourse aussi un code déjà consommé, si le marqueur d'envoi s'est perdu.

### État des problèmes de la première revue
| Problème | État |
|----------|------|
| MAJEUR 1 | corrigé (broker, fournisseur) ; reste : MINEUR 9 |
| MINEUR 1 | clos. Le bouton reste borné à 1 h alors que le message annonce plus |
| MINEUR 6 | **toujours ouvert** : `passed[:1]` ne fait toujours échouer aucun test (64 passés), contrairement à ce que dit le handoff de `test_a_refusal_for_the_day_gives_back_every_other_quota` (ses 4 refus sont trop peu pour épuiser le plafond de 10 par adresse) ; l'ordre reste sans test |
| MINEURS 2, 3, 4, 5, 7, 8 | ouverts, déclarés non traités |

### Non vérifié
Suite complète, couverture, 1447 tests frontend, lint et typage sur la tête fusionnée (non relancés), Playwright, build, fournisseurs SMS réels, déploiement progressif réel avec broker.

## Validation finale (2026-12-30)

**Commit examiné :** 12eda63 (`git diff 8286750..HEAD` ; d389416 `test` avant 12eda63 `fix`)
**VERDICT : APPROUVÉ**
Ouverts : BLOQUANT 0 · MAJEUR 0 · MINEUR 10

- **MAJEUR 2 corrigé.** Fournisseur dégradé rejoué sur 24 h, adresses variées : 40 codes, 120 SMS, 120 essais (864, 2 592 et 2 592 avant). Sans le plafond, le nouveau test échoue.
- **MAJEUR 3 corrigé.** Sans le marqueur, `test_an_undelivered_code_is_given_back_only_once` échoue.
- **MINEUR 6 :** `passed[:1]` est désormais détecté ; l'ordre des quotas reste sans test. **MINEUR 10 clos** (identifiant haché).
- **Pas de régression :** `apps/accounts` 780 passés. Lint, typage : résultats du développeur, non relancés ; suite complète non relancée.
- **MINEUR 12, nouveau :** « au pire 40 codes par jour » vaut quand la période des remboursements et celle du plafond journalier commencent ensemble. Ce sont deux périodes de 24 h indépendantes : décalées, **58 codes** ont été obtenus dans une même période (59 au maximum en théorie). Il faut un fournisseur dégradé à deux moments bien placés ; la borne reste fixe. À corriger dans le handoff, ou aligner la durée de `otp:refunds` sur celle de `phone-day`.
- Toujours ouverts : MINEURS 2, 3, 4, 5, 6 (ordre), 7, 8, 9, 11 et 12.
