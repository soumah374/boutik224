# Rapport QA BE-012-b – backend (avec revue de sécurité)

**Date :** 2026-12-28
**Commit examiné :** 8192580 (branche `fix/BE-012-b-code-lie-a-la-demande`, base `main`)
**VERDICT : APPROUVÉ** (fusion seulement avec le frontend adapté et son verdict)
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Le but de la tâche est atteint : sans l'identifiant de la demande, aucun chemin ne détruit ni n'invalide le code SMS d'une victime. La force brute du code SMS n'est pas aggravée. Les deux MAJEUR ne sont pas introduits par ce correctif, sauf la destruction du code d'équipe au plafond de 30, qui est un choix documenté et moins grave qu'avant.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Liaison à la demande, code d'équipe à part, points voisins | 9bc0573 | 24fc5d4 | oui |
| Adaptation des tests existants, et 3 tests nouveaux | 3530dcc | 24fc5d4 | partiel (3 tests écrits après le code, déclarés) |
| Suppression de compte avec Redis en panne | 3c9c56b | 24fc5d4 | non (test après le code, déclaré) |

Preuve d'échec initiale présente et cohérente : **oui**. Rejeu de `test_otp_challenge.py` sur 9bc0573 : `39 failed, 6 passed`, comme au handoff.

Anciens tests modifiés : pas d'affaiblissement. Les changements suivent le nouveau comportement (codes qui coexistent, code d'équipe non détruit par une IP). Le test de conflit de `discard_if_current` disparaît avec la fonction. Le quota « SMS » reste vérifié par `test_each_path_reports_its_quota`.

Mutations manuelles (copie jetable dans le conteneur) : 27 mutants, **24 tués**, 3 survivants (index non surveillé par `WATCH`, sans effet observable ; `ip_bucket` retiré du code d'équipe ; `no-store` retiré du 202 : voir MINEUR 3). Les quatre tests écrits après coup : trois tuent leur mutant (purge des codes à la suppression, panne de cette purge, étiquette de métrique). Celui du substitut UTF-16 passe aussi sans le nouveau code (DRF le refuse seul) : simple garde-fou.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 012 --cov` | 4644 passés, 2 ignorés ; couverture 99 % ; `otp.py` 98 %, `services.py` 99 % |
| Lint / format | `checks.sh 012` | code 0 |
| Typage | idem | mypy : 410 fichiers, aucun problème |
| Sécurité | idem (bandit) | code 0 ; `pip-audit` non relancé (dépendances inchangées) |
| Migrations | idem | No changes detected |
| Contrat OpenAPI | idem (`schema`) | à jour |
| Redis 7.4.7 réel | `apps/accounts` sur `btk-redis` base 9 | 760 passés, 6 échecs, tous sur des tests qui figent ou avancent l'horloge (les TTL réels ne la suivent pas) ; tests de concurrence : 14 passés ; base vidée |
| Fusion avec `main` (BE-045 fusionnée depuis) | `git merge-tree` | sans conflit ; suite non lancée sur le résultat fusionné |
| schemathesis, Playwright, Lighthouse, frontend | non lancés | frontend pas encore adapté |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre (`test_otp_challenge.py`) | OK |
|---------|----------------------------------------------|----|
| Sans le bon identifiant, le code de la victime survit | `test_guesses_without_the_right_id_never_touch_the_sms_code`, `test_the_right_code_is_refused_without_its_id`, `test_an_id_is_bound_to_its_number` | oui |
| 3 essais faux avec le bon identifiant détruisent le code | `test_three_wrong_guesses_with_the_right_id_destroy_the_code` | oui |
| Usage unique, expiration, quotas | `test_code_is_single_use`, `test_pending_codes_and_their_index_expire`, `test_otp_consume.py`, `test_otp_verify_quota_failures.py` | oui |
| Code admin avec protection contre la force brute | `test_team_code_*`, `test_an_ip_has_only_three_guesses_on_a_team_code`, `test_the_team_code_is_destroyed_at_the_overall_cap` | oui |
| Ni identifiant, ni code, ni numéro dans les journaux | `test_neither_id_code_nor_number_reach_the_logs` | oui |
| Contrat OpenAPI et changement frontend décrit | `test_openapi.py`, handoff § 5 et 6 | oui |
| Points voisins (503, quota IP, TTL de l'index) | `test_unavailability_*`, `test_requests_refused_by_the_number_quota_do_not_consume_the_ip_quota`, `test_the_index_of_failure_counters_expires` | oui |

## 4. Revue de sécurité

### 4.1 Destruction du code d'une victime sans son identifiant
| Chemin | Code SMS | Code d'équipe |
|--------|----------|---------------|
| Vérifications sans identifiant ou avec un faux, 40 IP | intact | détruit à 30 essais faux (au moins 10 IP ou /64) |
| Nouvelles demandes d'un tiers, et leurs essais | intact | intact |
| Génération d'un code d'équipe | intact | remplacé (par le personnel) |
| Suppression de compte | seulement par le titulaire ou le personnel | idem |
| Saturation des demandes en attente | impossible : aucune éviction, 3 demandes / 15 min | sans objet |

### 4.2 Force brute, comparée à `main` (mesurée sur les deux)
Essais réellement comparés, par fenêtre de 15 min et par numéro :

| | 1 IP | 2 IP | 10 IP et plus |
|---|---|---|---|
| Code SMS, `main` | 6 | 9 | 9 |
| Code SMS, branche | 6 | 9 | 9 |
| Code d'équipe, `main` | 3 | 3 | 3 |
| Code d'équipe, branche (par code généré) | 3 | 6 | 30 |

- Code SMS : plusieurs codes coexistent, mais chaque essai ne vise qu'un identifiant, et le quota de 3 demandes par numéro borne toujours à 9 essais. Probabilité : 9 x 10^-6 par fenêtre, 0,086 % par jour, 2,6 % par mois d'attaque continue sur un numéro. **Inchangé** (voir MAJEUR 2). À cheval sur deux fenêtres : 18 essais rapprochés, comme avant.
- Code d'équipe : 3 x 10^-5 par code, dix fois plus qu'avant. **Acceptable** : codes rares, déclenchés par le personnel, valables 5 min, et dont l'existence n'est pas observable. Le plafond tient sur des /64 différents d'un même /48.

### 4.3 Autres points vérifiés
- **Énumération :** numéro avec compte et numéro inconnu donnent les mêmes statuts, codes d'erreur, champs et en-têtes, sur une séquence comprenant les 429. Aucune lecture de la base avant la preuve du code. Numéro inconnu, identifiant faux, code faux et code de l'autre sorte sont identiques.
- **Identifiant :** `secrets.token_urlsafe(32)` (256 bits), empreinte HMAC seule dans Redis, lié au numéro par la clé et par le hash du code, inutilisable après succès ou expiration. Absent des journaux, des événements et des réponses 400 ; chiffré dans le message Celery.
- **Concurrence, Redis réel :** 200 tirages avec deux codes SMS et un code d'équipe justes en même temps : un seul succès, aucune clé restante. 30 essais faux simultanés : code détruit, aucun succès.
- **Panne de Redis à chaque commande** (demande et vérification) : 503, jamais de succès sans code consommé, aucun essai évalué puis révélé gratuitement. Une panne au seul remboursement laisse l'essai compté.
- **Code d'équipe sous attaque :** avec 29 essais faux simultanés, le bon code reçoit un 503 dans 40 cas sur 200 (conflits `WATCH`), sans être perdu ni compté. Sans conséquence.

### Le faux Redis
Les « scripts atomiques » sont des transactions `WATCH`/`MULTI`/`EXEC`, sans Lua. Les résultats observés avec fakeredis sont reproduits sur Redis 7.4.7.

## 5. Problèmes
### [MAJEUR] 1. Un tiers peut encore empêcher un numéro précis de se connecter
- **Où :** `backend/apps/accounts/services.py:108-113` (quota par numéro seul) ; `otp.py:146-155` (plafond global du code d'équipe).
- **Observé :** 3 appels à `/auth/otp/` sur le numéro visé, et sa demande suivante reçoit 429 pendant 15 min, renouvelable. Le secours par code d'équipe tombe avec 30 essais faux depuis 10 IP (`LOCKOUT demande victime=429 code equipe après 30 essais (10 IP)=401`). La personne n'a alors plus aucun accès, hors code déjà reçu.
- **Attendu :** un tiers ne peut pas priver seul une personne de connexion.
- **Gravité :** antérieur (quota) ou moins grave qu'avant (le code d'équipe tombait en 3 requêtes). Non bloquant ici.
- **Correction recommandée, avant l'ouverture au public** (les numéros WhatsApp des vitrines sont publics, donc les commerçants sont des cibles faciles) : quota de demandes par numéro **et** IP (3 / 15 min), plafond global par numéro plus haut (9 / 15 min) **et** plafond journalier (environ 20), pour ne pas élargir la force brute. Une attaque depuis plusieurs IP resterait possible mais plus coûteuse ; le code d'équipe reste le secours. Surveiller `boutik_quota_reached_total{scope="otp_phone"}`.

### [MAJEUR] 2. Aucun plafond journalier sur la force brute du code SMS
- **Où :** `config/settings/base.py:147-148`.
- **Observé :** 9 essais par 15 min sans autre limite dans le temps : 0,086 % par jour et par numéro, environ 27 % sur un an ; sur 10 000 numéros attaqués en continu avec assez d'IP, environ 9 comptes par jour (au prix de 2,9 millions de SMS payés par la plateforme).
- **Attendu :** un plafond journalier de demandes par numéro, et une alerte sur le volume de SMS.
- **Gravité :** antérieur et inchangé. À traiter avec le MAJEUR 1 (même réglage), avant l'ouverture au public.

### [MINEUR] 1. Saisir le SMS d'une autre demande détruit son propre code
- **Observé :** après la demande d'un tiers, la victime saisit 3 fois le dernier SMS reçu avec son identifiant : 401, puis son propre code aussi est refusé. Sur `main`, le dernier SMS ouvrait la session. Même effet après un renvoi si les SMS arrivent dans le désordre.
- **Attendu :** au moins un texte d'interface (« le code reçu juste après votre demande ; sinon essayez l'autre »), ou un repère court commun au SMS et à l'écran.

### [MINEUR] 2. IP partagée : le chemin SMS peut aussi être bloqué par un voisin
Avec 2 demandes sur le numéro visé et 6 essais faux depuis la même IP, le bon code de la victime reçoit 429. Le handoff § 7 ne le signale que pour le code d'équipe.

### [MINEUR] 3. Deux protections sans test
`services.py` : retirer `ip_bucket` devant `consume_team_code` ne fait échouer aucun test (chaque adresse IPv6 aurait ses 3 essais). `api/views.py` : retirer `Cache-Control: no-store` du 202 non plus.

### [MINEUR] 4. `ADMIN_OTP_CODE_MAX_ATTEMPTS` non borné au démarrage
Une valeur nulle rend tous les codes d'équipe inutilisables, une valeur énorme supprime le plafond.

### [MINEUR] 5. Quatre tests écrits après le code
Déclarés au handoff, cas d'erreur ou annexes (voir § 1).

### [MINEUR] 6. `services.py` à 820 lignes
Découpage à prévoir (OTP d'un côté, comptes de l'autre).

## 6. Conditions avant fusion (connues, non comptées)
- Frontend adapté sur cette branche (handoff § 6) : sans `challenge_id`, **aucune connexion par SMS ne fonctionne**. Le schéma n'ajoute qu'un champ facultatif en requête, mais le comportement est incompatible ; accepté sans `/v2` parce que le handoff indique que rien n'est déployé (non vérifiable ici).
- Client TypeScript à régénérer après fusion de `main`.

## 7. Tâches de suivi proposées
- Quotas de demande (MAJEUR 1 et 2), avant l'ouverture au public.
- Frontend : MINEUR 1.
- MINEURS 2 à 4 et 6 à regrouper.

## 8. Non vérifié
schemathesis, Playwright, Lighthouse, `mutmut`, `pip-audit`, comportement derrière un vrai proxy, envoi réel de SMS, `docs/specs` (absent).
