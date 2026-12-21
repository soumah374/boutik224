# Rapport QA BE-011 – backend (Demande de code OTP)

**Date :** 2026-12-21 (revue rétroactive : BE-011 est déjà dans main, arrivée par la PR #8 puis BE-010 / PR #10)
**Commit examiné :** 1a31384 (commits d'origine : 014001a, 2c50ec1, cc0ac2a, 5a83ab4, 9ea0619)
**VERDICT : APPROUVÉ** (réserves : les trois MAJEUR deviennent des tâches de suivi ; mutation partielle, voir §2)
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Envoi SMS, hash HMAC, quotas numéro et IP, IP client, anti-énumération, non-journalisation, pannes, configuration | 014001a (00:17:00) et 2c50ec1 (00:17:31, lint des tests et squelette de configuration) | cc0ac2a (00:20:16) | oui |
| Noms de composants OpenAPI | (aucun comportement nouveau) | 5a83ab4 (refactor) | sans objet |

Preuve d'échec initiale présente et cohérente : oui, avec réserve. Le handoff annonce « 85 failed, 319 passed » et le message du commit dit 86 ; le rejeu n'a pas été fait (étape facultative), donc non vérifié. Le premier commit rouge contient `redis_client.py`, `sms.py` et `InMemorySmsSender` complets (infrastructure de fixtures), ce que le handoff déclare. Le refactor 5a83ab4 ajoute 13 lignes de tests de couverture (déclaré). Les tests vérifient des comportements (valeurs de quota, `Retry-After` exact, hash lié au numéro, absence du code dans caplog, Redis, outbox, cache). Aucun `skip`/`xfail` injustifié repéré.

## 2. Résultats automatiques
Phase 2 sur une pile Docker isolée (db, redis, api), commit 1a31384.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests BE-011 | `pytest` sur test_otp_request_api, test_otp_storage, test_otp_secrecy, test_otp_configuration, test_rate_limit, test_client_ip, test_sms, test_exceptions | 115 passés en 5,25 s |
| Tests + couverture (suite complète) | `scripts/ci_checks.sh tests` (revue BE-008, même commit) | 880 passés, 98,44 % (seuil 90), repris de `docs/qa/BE-008-backend.md`, non relancé |
| Lint / format, typage, bandit, pip-audit, migrations, schéma | `scripts/ci_checks.sh ...` (revue BE-008, même commit) | tous OK, repris de `docs/qa/BE-008-backend.md`, non relancés |
| Redis réel 7 (compose) | tests jetables sur la base de données Redis n° 5 | 30 appels concurrents sur une même clé (limite 3) : exactement 3 autorisés, compteur 30, TTL 900 ; hash OTP (`hash`, `attempts`, `issued_at`) avec TTL 300 ; endpoint : 202, 202, 202 puis 429 avec `Retry-After: 900` ; clés `otp:code:<hash>`, `otp:quota:ip:<hash>`, `otp:quota:phone:<hash>` (aucun numéro ni IP en clair) |
| Mutations manuelles (sans mutmut) | script de 12 mutations (aléa non cryptographique, SHA-256 sans clé, `EXPIRE` sans `NX`, limite `<` au lieu de `<=`, suppression de la purge après échec SMS, suppression du TTL, suppression du `DEL`, lecture de la 1re entrée de X-Forwarded-For, échec Redis ouvert, suppression de `Retry-After`, absence de zéros initiaux, IP brute) | **Non vérifié** : la sortie de la première passe a été perdue (dernière ligne vide, sauf M7) et la relance a été refusée par l'environnement. Seul résultat fiable : M7 (suppression du `DEL` dans `store_code`) survit, 85 passés ; mutant équivalent car `HSET` écrase les trois champs. Mutation unitaire isolée : limite `<` au lieu de `<=` fait échouer `test_allows_up_to_limit_then_blocks`. Les autres mutations restent à rejouer. Les arbres ont été restaurés (`git status` vide) |
| Contrat OpenAPI | lecture de `openapi/schema.yml` ; `scripts/ci_checks.sh schema` (BE-008) | `auth_otp_request` documente 202, 400, 429, 503 et l'en-tête `Retry-After` (lignes 141 et 201) ; schéma à jour |
| Schemathesis, bundle, Lighthouse, Playwright | | sans objet (API non lancée en schemathesis, pas de frontend) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Code à 6 chiffres, source `secrets`, zéros initiaux | test_zero_padded_code (`randbelow(1_000_000)`), test_request_sends_one_sms_... | oui |
| Hash conservé 5 min, HMAC à clé distincte | test_otp_storage.py (HMAC, pas un SHA-256 nu, lié au numéro, TTL 300 s, nouvelle demande = nouveau hash) ; test_otp_configuration.py (clé obligatoire, ≥ 32 caractères, distincte de BLIND_INDEX_KEY) | oui |
| Envoi via l'interface SMS | test_request_sends_one_sms_to_normalized_number_with_six_digit_code ; test_sms_text_is_in_french_and_mentions_validity | oui |
| 3 / 15 min / numéro, 4e demande en 429 | test_fourth_request_in_window_is_429_rate_limited_with_retry_after ; variantes d'un même numéro (test_same_number_in_different_formats_shares_quota) ; réinitialisation de la fenêtre | oui |
| 10 / heure / IP | test_eleventh_request_per_hour_from_one_ip_is_429 ; X-Forwarded-For ignoré par défaut | oui |
| Réponse identique, numéro connu ou non | test_response_is_identical_whether_account_exists_or_not (corps, en-têtes, même nombre de requêtes SQL, aucune lecture de `accounts_user`) | oui |
| Code en clair jamais stocké ni journalisé | test_otp_secrecy.py (caplog DEBUG, échec fournisseur, Redis, outbox, cache) ; test jetable QA (exception portant le texte du SMS : code, numéro, `SmsLog`, corps de réponse propres) | oui |
| Code d'erreur `RATE_LIMITED` | code réel `rate_limited` (minuscules) | convention du projet, voir mineur m1 |
| Fournisseur dev_file interdit en prod | test jetable : `SMS_PROVIDERS` = `dev_file`, `memory` ou `aggregator,dev_file` refusés par `config.settings.prod` ; `DevFileSmsSender` avec `DEBUG` faux lève `ImproperlyConfigured` | oui |
| Échecs externes | fournisseur HS : 503 `otp_unavailable`, code purgé, quota consommé ; Redis HS (rate limit ou `store_code`, test jetable) : 503, aucun SMS (échec fermé) | oui |

## 4. Problèmes
### [MAJEUR] M1. Quota IP partagé derrière un reverse-proxy tant que `TRUSTED_PROXY_COUNT` n'est pas réglé
- **Où :** `backend/config/settings/base.py:173` (défaut 0), `backend/config/settings/prod.py` (aucune exigence), `backend/apps/core/client_ip.py:36-47`.
- **Observé :** avec le défaut, seule l'adresse du pair TCP est utilisée. Derrière un ingress, tous les clients partagent la même adresse source et donc le même quota de 10 demandes par heure. Constaté en test jetable : 12 numéros différents depuis une même adresse source, 10 acceptés puis 429. Le handoff §9 le mentionne comme consigne de déploiement ; rien ne l'impose au démarrage.
- **Attendu :** le démarrage en production exige un choix explicite (0 assumé ou nombre de proxies), ou un contrôle équivalent.
- **Suivi :** tâche corrective BE-001-a, déjà au suivi.

### [MAJEUR] M2. Envoi SMS synchrone dans la requête, sans réglage de concurrence dans l'image
- **Où :** `backend/apps/accounts/services.py:92`, `backend/apps/core/sms_service.py`, `backend/Dockerfile` (dernière ligne : `gunicorn config.wsgi:application --bind 0.0.0.0:8000`).
- **Observé :** avec la bascule BE-014, une requête peut durer jusqu'à `SMS_FAILOVER_BUDGET_SECONDS` (15 s par défaut, `base.py:146`). Le Dockerfile ne fixe ni `--workers` ni `--threads` : sans réglage externe (par exemple `WEB_CONCURRENCY`), gunicorn démarre un seul worker synchrone, qu'une panne du fournisseur peut occuper. Les quotas bornent l'exposition mais ne l'annulent pas. Le choix synchrone (le code ne traverse ni broker ni outbox) est documenté et défendable.
- **Attendu :** configuration gunicorn explicite (workers, threads, timeout cohérent avec le budget de bascule) ou décision documentée.
- **Reproduire :** lire le `CMD` du Dockerfile ; non mesuré en charge.

### [MAJEUR] M3. Quota par numéro consommable par un tiers (inhérent à la spécification)
- **Où :** `backend/apps/accounts/services.py:62-92`.
- **Observé :** trois demandes d'une tierce personne suffisent à empêcher un numéro de recevoir un code pendant la fenêtre de 15 minutes, et le quota est aussi consommé quand le fournisseur échoue (test `test_failed_send_still_consumes_quota`). Assumé dans le handoff §9 ; ce n'est pas une divergence avec le critère.
- **Attendu (suivi) :** mesures d'exploitation : métrique ou alerte sur les 429 par numéro, message produit clair côté frontend, et réexamen des seuils avec le vrai trafic (le handoff soulève aussi le CGNAT pour le quota IP).

### [MINEUR] m1. Code d'erreur en minuscules
- `rate_limited` au lieu de `RATE_LIMITED` du critère (`backend/apps/core/exceptions.py:74`). Convention du projet (`validation_error`) ; schéma et frontend cohérents. À signaler, non compté comme défaut de fond (compté ici en mineur pour trace).

### [MINEUR] m2. Un échec SMS supprime aussi l'ancien code encore valide
- `backend/apps/accounts/services.py:93-98` avec `otp.py:store_code`. Une redemande remplace d'abord l'ancien code, puis l'échec supprime le nouveau : l'utilisateur n'a plus de code valide. Acceptable (503 puis nouvelle demande), mais non documenté.

### [MINEUR] m3. Contrôle de `OTP_HASH_KEY` limité à `BLIND_INDEX_KEY`
- `backend/apps/accounts/otp.py:38-46` ne compare pas à `SECRET_KEY`, `JWT_SIGNING_KEY` ni aux clés Fernet.

### [MINEUR] m4. Une seule clé pour l'empreinte du numéro et celle de l'IP
- `backend/apps/accounts/services.py:70` utilise `blind_index` (BLIND_INDEX_KEY) pour l'IP et le numéro. Sans risque pratique ; séparation des usages à envisager.

### [MINEUR] m5. Écart de chiffre du handoff
- Message du commit 014001a : 86 échecs ; handoff : 85. Cosmétique.

## 5. Tâches de suivi proposées
- BE-001-a (déjà au suivi) : exiger un réglage explicite de `TRUSTED_PROXY_COUNT` en production (M1).
- Configurer gunicorn (workers, threads, timeout) et documenter le choix de l'envoi synchrone ; mesurer l'effet d'une panne du fournisseur (M2).
- Ajouter une métrique ou alerte sur les 429 d'OTP et réexaminer les seuils avec le trafic réel (M3).
- Rejouer les 12 mutations manuelles de l'étape 2 (ou `mutmut` sur `apps/accounts/otp.py`, `apps/core/rate_limit.py`, `apps/core/client_ip.py`) pour confirmer que chaque règle est protégée par un test.
- Documenter le comportement de m2 par un test.

## Points non vérifiés
- Cahier des charges F-01 et séquence 3.1 : `docs/specs/` absent du dépôt ; critères pris dans `taches-backend.md`.
- Résultats des mutations M1 à M6 et M8 à M12 (voir §2).
- Rejeu du rouge initial (85 ou 86 échecs) : étape facultative non faite.
- Comportement sous charge et avec un vrai fournisseur SMS (aucun appel réel autorisé).
- `sms_failover.py` et `sms_adapters.py` relus seulement pour les logs : le détail relève de la revue BE-014 (`docs/qa/BE-014-backend.md`).
