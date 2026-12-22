# Rapport QA BE-012 – backend

**Date :** 2026-12-21
**Commit examiné :** 1a31384 (revue rétroactive : BE-012 est déjà dans `main`, PR #11 ; commits d'origine 2ba561c test, e880dc6 feat, 9c8f805 et 1a4580c handoff). Le comportement est jugé sur le code actuel, après BE-013 (rotation, appareils) et BE-015 (anonymisation).
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

Les constats déjà traités dans `docs/qa/BE-013-backend.md` (rejeu d'un ancien refresh, perte de réponse du refresh, purge des appareils) et `docs/qa/BE-015-backend.md` ne sont pas répétés. La demande de code (BE-011) est hors périmètre.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Vérification, essais, expiration, usage unique, création, appareils, quota, secret des logs, config JWT | 2ba561c | e880dc6 | oui |

Le commit rouge ne contient que des squelettes inertes (`Device`, `consume_attempt` renvoyant faux, `check_configuration` vide). Les seuls tests modifiés dans le commit feat sont déclarés au handoff et n'affaiblissent rien : `_import_prod` (SMS_SENDER factice écrasé) et le test de course à la création de l'utilisateur, réécrit pour couvrir les deux échecs réels (`phone_taken`, `IntegrityError`).

Preuve d'échec initiale (88 failed, 415 passed) : cohérente par lecture (404 naturels, squelettes inertes) ; rejeu du commit rouge non effectué (étape facultative) : non vérifié.

Essais de mutation manuels (tests ciblés, 85 tests, mutation annulée après chaque essai ; `git status` propre ensuite) :

| Mutation | Résultat |
|----------|----------|
| `compare_digest` remplacé par `==` | tué (1 échec) mais uniquement par un test qui espionne l'appel (voir MINEUR 4) |
| `attempts + 1 >= max` remplacé par `>` (3e échec n'invalide plus) | tué (plusieurs échecs) |
| Suppression du code après succès (usage unique) | tué |
| Contrôle `is_active` retiré | tué (1 échec) |
| Quota IP désactivé | tué (4 échecs) |
| Garde `attempts < max` retirée | tué (1 échec) |
| `phone_verified_at` plus renseigné | tué (2 échecs) |

7 mutants sur 7 tués.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests ciblés BE-012 + couverture | `pytest --create-db apps/accounts/tests/test_otp_verify_api.py test_otp_consume.py test_otp_verify_concurrency.py test_otp_verify_secrecy.py test_jwt_configuration.py --cov=apps.accounts` | 98 passed, 1 avertissement (clé HMAC de test courte, attendu). Les lignes de `verify_otp`, `consume_attempt` et `issue_tokens` sont couvertes (non couvert dans `otp.py` : 40, 44, 79, 128-129 = configuration, `discard_code`, repli `_to_int`). |
| Concurrence, 5 passages | `pytest test_otp_consume.py test_otp_verify_concurrency.py` x5 | 5/5 verts (11 passed à chaque fois) |
| Concurrence avec le VRAI Redis 7 | script jetable : 20 threads avec le bon code ; 30 threads avec un faux code | 1 succès sur 20, entrée supprimée ; 30 faux : 0 succès, 0 erreur (aucun `WatchError`), entrée supprimée |
| Suite complète, ruff, mypy, bandit, pip-audit, migrations, schéma | non relancés | passés sur ce même commit pendant la revue BE-008 : 880 tests, couverture 98,44 % (cf. `docs/qa/BE-008-backend.md`) |
| Rejeu du commit rouge | non fait | facultatif, non vérifié |
| schemathesis | non lancé | non vérifié |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Code correct : 200, jetons, access 15 min, refresh 30 j lié à l'appareil | `test_otp_verify_api.py` (jetons décodés : exp 900 s / 30 j, claim `device`, `jti`) | oui |
| Code faux ou expiré : 401 | `test_otp_verify_api.py` (faux, freezegun 301 s refusé / 299 s accepté) | oui |
| 3 échecs : code invalidé | `test_otp_verify_api.py`, `test_otp_consume.py` (mutation M2 tuée) | oui |
| Usage unique, accès simultanés | `test_otp_consume.py`, `test_otp_verify_concurrency.py` (+ vrai Redis, ci-dessus) | oui |
| Création au premier passage puis connexion | `test_otp_verify_api.py` (`is_new_user`, 4 formats de numéro) | oui |
| Même réponse pour tous les échecs | `test_otp_verify_api.py` (corps et en-têtes identiques) | oui |
| Compte désactivé | `test_otp_verify_api.py` (403, code consommé, aucun appareil) | oui |
| Redis en panne | `test_otp_verify_api.py` (503, échec fermé) | oui |
| Secret absent des logs | `test_otp_verify_secrecy.py` | oui |
| Claims et clé JWT | `test_jwt_configuration.py` ; vérifié en exécutant : claims `user_id`, `device`, `jti`, `exp`, `iat`, `token_type` (aucune donnée personnelle), en-tête `HS256` | oui |

Non vérifiable (`docs/specs/` absent) : F-01, F-04 et séquence 3.1 (ordre des appels, exigences sur les comptes internes, durée de session).

## 4. Problèmes
### [MAJEUR] 1. Un tiers peut invalider le code d'un autre utilisateur
- **Où :** `backend/apps/accounts/otp.py:109-114` (compteur lié au numéro), `services.py:129-159`.
- **Observé (vérifié par un test jetable) :** après la demande de code d'un utilisateur, 3 codes faux envoyés avec son numéro depuis une autre IP donnent 3 x 401 puis le bon code est refusé (401). Le compteur dépend du numéro, pas de l'appelant. Seul le quota de 20 requêtes / 15 min par IP freine l'opération, et l'utilisateur doit redemander un SMS (3 par 15 min et par numéro).
- **Attendu :** comportement conforme au critère (3 essais), mais déni de service ciblé non traité ni documenté. Décider d'une atténuation : compteur d'échecs distinct par IP ou appareil, verrou progressif, ou acceptation explicite documentée.
- **Reproduire :** test jetable : demander un code, 3 vérifications fausses, puis le bon code.

### [MAJEUR] 2. Quota IP faussé selon la confiance dans le proxy et le partage d'IP
- **Où :** `backend/apps/core/client_ip.py:34`, `backend/config/settings/base.py:173` (`TRUSTED_PROXY_COUNT` = 0 par défaut), `services.py:116-126`.
- **Observé :** vérifié : 20 vérifications donnent 401, la 21e donne 429, succès comptés comme les échecs. Derrière un ingress non configuré, tous les clients partagent l'IP du proxy (20 vérifications / 15 min pour tout le pays) ; il en va de même pour le NAT opérateur mobile.
- **Attendu :** valeur configurée au déploiement, et quota qui ne pénalise pas les succès.
- **Suivi :** tâche corrective BE-001-a déjà au suivi ; ne rien ajouter ici. Compter seulement les échecs reste à décider.

### [MAJEUR] 3. Comptes internes (admin, modérateur) connectables par OTP seul : décision produit à prendre avant BE-062
- **Où :** `backend/apps/accounts/services.py:147-158`.
- **Observé :** vérifié : un utilisateur `role=admin`, `is_staff=True` obtient un 200 avec jetons par le seul code SMS. Aucun test ne fixe ce comportement. Aucun endpoint de back-office n'existe encore (aucune permission staff dans les vues ; `/admin/` Django reste par session et mot de passe, donc non atteint par ces jetons). L'exposition est donc nulle aujourd'hui.
- **Attendu :** décision de l'utilisateur (question posée, réponse en attente) avant BE-062 : second facteur, canal distinct, ou acceptation du risque d'échange de SIM pour les rôles internes.

### [MINEUR] 1. Code consommé si la création de l'utilisateur ou l'émission échoue
- **Où :** `services.py:140-158`.
- **Observé :** vérifié avec une panne simulée après vérification : 500, code supprimé dans Redis. L'utilisateur doit redemander un SMS (coût, quota).
- **Attendu :** soit réponse 503 maîtrisée, soit test qui fixe le comportement accepté.

### [MINEUR] 2. `device_name` libre
- **Où :** `api/serializers.py:68`.
- **Observé :** le caractère nul est refusé (400, vérifié) ; les retours à la ligne et le HTML sont acceptés (non vérifié par exécution). Stocké et renvoyé tel quel.
- **Attendu :** assainir ou documenter avant l'affichage en back-office.

### [MINEUR] 3. Clé JWT de développement par défaut dans `compose.yaml:41`
Valeur de repli `:-` utilisée seulement hors production (la production exige la variable et `check_configuration` valide la longueur). Risque de copie par erreur.

### [MINEUR] 4. La mutation `compare_digest` n'est tuée que par un test d'implémentation
`test_otp_consume.py::test_hash_comparison_is_constant_time` espionne l'appel. La propriété (temps constant) n'est pas testable par comportement ; acceptable, mais le test casse à tout refactor équivalent.

### [MINEUR] 5. Force brute cumulée sans plafond
Le plafond est de 3 codes / 15 min par numéro et 3 essais par code (9 devinettes / 15 min sur 10^6), sans verrou cumulé ni alerte, car une nouvelle demande remet le compteur à zéro par conception. Acceptable pour l'échelle prévue ; à documenter. Les conflits WATCH (`MAX_WATCH_RETRIES` = 10) n'ont pas produit d'erreur à 30 requêtes simultanées sur le vrai Redis ; au-delà, un 503 reste possible (échec fermé).

## 5. Tâches de suivi proposées
- MAJEUR 1 : décider et tester une atténuation du verrouillage d'un tiers.
- MAJEUR 2 : BE-001-a (déjà au suivi) ; y ajouter l'option « ne compter que les échecs ».
- MAJEUR 3 : trancher le second facteur des rôles internes avant BE-062 et épingler le choix par un test.
- MINEURS : test d'épinglage de la perte du code sur panne base, assainissement de `device_name`, retrait du repli de clé dans `compose.yaml`.
