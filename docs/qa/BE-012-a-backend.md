# Rapport QA BE-012-a – backend

**Date :** 2026-12-23
**Commit examiné :** 473fea4 (branche `fix/BE-012-a-compteur-essais-otp`, base `origin/main` 9205299)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Seuls les échecs comptent, quota par IP et numéro, code admin, `refund` | 8190e36 | 3a15f07 | oui |
| Correction d'un test (lecture des seuls compteurs) | e338bb1 | 3a15f07 | oui |
| Compteur par numéro indisponible : 503 | ad88aaf | 3a15f07 | non (test après le code, déclaré au handoff) : voir MINEUR 5 |

Preuve d'échec initiale présente et cohérente : **oui**. Rejeu de 8190e36 (code antérieur) : `22 failed, 15 passed`, mêmes assertions qu'au handoff. Le commit rouge ne contient que des tests.

e338bb1 n'affaiblit rien : le test ne fait plus `GET` sur l'ensemble d'index (`WRONGTYPE`), et vérifie en plus le nombre de compteurs (7). Le reste du commit est de la mise au format.

Essais de mutation manuels (copie jetable, `mutmut` non lancé) : 11 mutants tués sur 12 (retrait de chaque remboursement, remboursement avant vérification, quota par numéro neutralisé, index non alimenté, remise à zéro admin retirée, clé sans IP, IP en clair dans la clé, `SET NX` retiré, fenêtre prolongée, panne de remboursement propagée). Le retrait de la levée 503 du compteur par numéro est tué par ad88aaf. **Survivant :** suppression de l'expiration de l'ensemble d'index (MINEUR 1).

## 2. Résultats automatiques
Conteneur `backend-api` (même `uv.lock`), PostGIS et Redis dédiés, copie `git archive` de 473fea4.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `scripts/ci_checks.sh all` (code 0) | **2080 passed**, 1 avertissement ; couverture **98,32 %** (seuil 90) |
| Lint / format | idem | All checks passed ; 345 fichiers conformes |
| Typage | idem | mypy : aucun problème sur 345 fichiers |
| Sécurité | idem | bandit : aucun constat (avertissements `nosec` existants) ; pip-audit : aucune vulnérabilité, 1 ignorée (CVE-2026-137940, Pillow, documentée) |
| Migrations | idem | No changes detected |
| Contrat OpenAPI | idem ; `npm run api:generate` | schéma à jour ; client généré identique au fichier commité |
| Outillage | `check_tooling.sh`, `test_ci_scripts.sh` | OK ; « CI SCRIPTS OK (45 cas) » |
| Redis 7 réel | script jetable | 90 `hit` simultanés, limite 20 : 20 autorisés ; 90 comptages puis remboursements : 0 avec TTL ; remboursement d'une clé absente : 0 avec TTL ; remise à zéro : clés supprimées |
| Frontend lint / typage | `npm run lint`, `npm run typecheck` | OK |
| Frontend tests | `vitest run --coverage` | 4 passages : 2 avec 1055/1055 (couverture 99 %), 2 avec 1 échec chacun, sur deux tests différents (`SessionIsolation`, `HomePage`). Instables, hors du diff (le frontend ne change que d'un commentaire). Node 21.0.0 local, le projet exige 22 |
| Bundle | `npm run build` | OK ; `index` 110 Ko + `schemas` 40 Ko gzip |
| npm audit | `npm audit --audit-level=high` | 12 vulnérabilités (dont `vitest`, `jsdom`, outils de dev) ; `--omit=dev` : 1 modérée (`i18next`). Existantes : `package-lock.json` inchangé |
| schemathesis, Playwright, Lighthouse | non lancés | aucun code d'interface modifié |

Une première tentative du script Redis à 200 threads a levé `MaxConnectionsError` (limite du pool de redis-py 8.2.1) : sans rapport avec ce correctif, et traduit en 503 par le code.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre (`test_otp_verify_quota_failures.py`) | OK |
|---------|-----------------------------------------------------------|----|
| Une connexion réussie ne consomme aucun quota (BE-012 MAJEUR 2) | `test_successful_verifications_do_not_consume_the_ip_quota`, `..._number_quota`, `test_simultaneous_logins_leave_the_failure_counters_at_zero` | oui |
| Un succès n'efface pas les échecs | `test_successes_do_not_erase_previous_failures` | oui |
| Limite stricte sous concurrence | `test_simultaneous_wrong_guesses_never_exceed_the_quota` | oui |
| Une source ne détruit plus sans fin les codes (BE-012 MAJEUR 1) | `test_one_ip_cannot_keep_destroying_the_codes_of_a_number` | partiel : voir MAJEUR 1 |
| Pas d'énumération, pas de donnée personnelle | `test_number_quota_is_the_same_for_a_number_without_any_code`, `..._without_personal_data` | oui |
| Échec fermé si Redis tombe | `test_number_quota_unavailable_fails_closed` et tests BE-012 | oui |
| Code admin | les 3 tests `test_admin_code_*` | oui |
| Règles BE-012 inchangées (3 essais, usage unique) | tests BE-012, verts | oui |

### Points de sécurité examinés
- **Remboursement :** chaque requête ajoute une unité puis n'en rend qu'une, seulement après un succès : son propre compte ne permet pas de regagner du quota, et il n'y a pas de double remboursement. Compteur jamais négatif ni sans TTL. Seul cas : un succès à cheval sur deux fenêtres rend une unité à la suivante, au prix d'un code valide (demandes plafonnées) ; négligeable.
- **Panne de Redis :** fermé avant la lecture du code ; une panne au remboursement laisse l'essai compté.
- **Énumération :** même comptage et mêmes réponses que le numéro ait un compte, un code ou rien.
- **Données :** clés et membres d'ensemble en empreintes HMAC, rien de nouveau dans les logs.
- **IP :** `get_client_ip` inchangé ; `TRUSTED_PROXY_COUNT` est obligatoire en production (`prod.py:43`).
- **Code admin :** n'efface que les compteurs par numéro ; le code garde ses 3 essais.

## 4. Problèmes
### [MAJEUR] 1. Un tiers peut encore bloquer la connexion d'un numéro (MAJEUR 1 de BE-012 atténué seulement)
- **Où :** `backend/apps/accounts/services.py:249-264`, `otp.py:181-189`, `core/rate_limit.py:25-31` (fenêtre fixe).
- **Observé (tests jetables) :**
  - une IP, dans une fenêtre : 2 codes détruits, le 3e survit, la victime se connecte ;
  - **deux IP : les 3 codes sont détruits avec 9 requêtes**, la victime reçoit 401 et sa demande de SMS suivante 429 (15 min sans connexion, hors code admin) ; l'attaque est renouvelable ;
  - **une seule IP, à cheval sur la fin de sa propre fenêtre : 3 codes détruits en 11 s** (le handoff § 7.2 n'annonce que 2) ;
  - 6 échecs depuis une IP partagée (NAT d'opérateur) bloquent le numéro visé pour cette IP, **bon code compris**, et un nouveau SMS n'y change rien.
- **Attendu :** un tiers ne peut pas consommer les essais du code d'un autre.
- **Gravité :** non bloquant pour ce correctif. L'état est meilleur qu'avant (une IP avec 9 requêtes suffisait à tout moment), le risque est une gêne sans prise de compte, et la parade complète change le contrat.
- **Recommandation :** ouvrir une tâche (BE-012-b) qui lie le code à la demande : `/auth/otp/` renvoie un identifiant opaque, exigé par `/auth/verify/` pour consommer un essai ; prévoir le parcours « J'ai déjà un code » et le code admin. Jusque-là, accepter le risque explicitement et surveiller `boutik_quota_reached_total{scope="verify_number_ip"}`.

### [MAJEUR] 2. L'écran de connexion invite à redemander un code pendant le blocage
- **Où :** `frontend/src/features/auth/LoginPage.tsx:189-199` (et `ResendCode`).
- **Observé (lecture du code, non exécuté) :** après un 429 de `/auth/verify/`, le message « Réessayez dans … » s'affiche, mais le bouton « Recevoir un nouveau code par SMS » reste actif. Le toucher efface le message (`verify.reset()`), annonce « Un nouveau code a été envoyé », et la saisie suivante redonne 429. Un SMS est payé et le quota de demandes de la personne consommé pour rien.
- **Attendu :** pendant le délai `Retry-After`, le renvoi est désactivé ou le texte dit qu'un nouveau code ne lève pas le blocage (handoff § 5).
- **Reproduire :** saisir 6 codes faux (en redemandant un code après le 3e), puis redemander un code et le saisir.
- **Suivi :** tâche frontend ; le contrat ne change pas (mêmes statut et code), d'où le classement non bloquant.

### [MINEUR] 1. Expiration de l'ensemble d'index non testée, membres jamais purgés
`verify_quota.py:33-38` : retirer `pipe.expire` ne fait échouer aucun test (la clé resterait pour toujours). Tant qu'un numéro reçoit des essais à moins de 15 min d'intervalle, les membres périmés s'accumulent (volume borné par le quota par IP).

### [MINEUR] 2. Les pannes comptent comme des échecs
Observé : 6 réponses 503 (panne simulée de `otp.consume`), puis 429 pendant 15 min, alors que le code est encore valide et que l'interface dit « Gardez votre code et réessayez ». Un remboursement sur `VerificationUnavailableError` l'éviterait.

### [MINEUR] 3. Les requêtes refusées par le quota par numéro consomment le quota de l'IP
Observé : 20 essais sur un numéro (6 x 401, 14 x 429), puis un autre abonné derrière la même IP reçoit 429 (900 s) avec son bon code. Comportement équivalent à l'ancien, mais la description du contrat (« tentatives ») gagnerait à le préciser, ou le remboursement de l'unité IP sur ce refus serait préférable.

### [MINEUR] 4. Le test d'absence de donnée personnelle ignore les ensembles Redis
`apps/accounts/tests/otp_helpers.py:32-44` (`all_redis_content`) ne lit pas les membres des `set`, donc pas ceux de `otp:verify:fails:*`. Vérifié à la lecture : ils ne contiennent que des empreintes.

### [MINEUR] 5. Test ad88aaf écrit après le code
Branche d'erreur seule, déclarée au handoff ; le test échoue bien si la levée 503 est retirée (vérifié). Écart à la règle TDD, sans conséquence sur la qualité.

## 5. Tâches de suivi proposées
- BE-012-b : lier le code à la demande (MAJEUR 1), décision produit préalable.
- FE : état « bloqué » de l'écran de saisie du code (MAJEUR 2).
- MINEURS 1 à 4 à regrouper ; découper `services.py` (720 lignes).
- Hors tâche : tests frontend instables, mise à jour de `vitest`, `jsdom` et `i18next`.

## 6. Décisions qui reviennent à l'utilisateur
1. Accepter le risque résiduel du MAJEUR 1 ou planifier la liaison du code à la demande (changement de contrat).
2. Seuil 6 : **le conserver** est recommandé (deux codes complets ; 3 bloquerait une personne qui se trompe trois fois). Réglable par `VERIFY_NUMBER_IP_LIMIT` (non transmis par `compose.yaml`, comme `VERIFY_IP_LIMIT`).

## 7. Non vérifié
schemathesis, Playwright, Lighthouse, `mutmut`, `pre-commit`, comportement derrière un vrai proxy, frontend sous Node 22, `docs/specs` (absent). Les fusions avec BE-013-b et BE-014-d sont sans conflit textuel (`git merge-tree`), mais la suite n'a pas été lancée sur le résultat fusionné.
