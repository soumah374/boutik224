# Rapport QA BE-013 – backend

**Date :** 2026-12-21
**Commit examiné :** b3b773f (branche `feat/BE-013-refresh-appareils`, base `origin/main` = e4196cd)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Rotation, réutilisation, forgés, quota (refresh) | ceac829 | 6bc9c0f | oui |
| Déconnexion, appareils, révocation depuis un autre | ceac829 | 6bc9c0f | oui |
| Authentification liée à l'appareil, secret des logs, concurrence | ceac829 | 6bc9c0f | oui |

Un seul commit `test` puis un seul commit `feat` (granularité grossière, acceptable : un seul lot cohérent, 4 fichiers de test).

Preuve d'échec initiale présente et cohérente : **oui**. Reproduite en extrayant `ceac829` : `67 failed, 515 passed` (identique au handoff), échecs par assertions : 20x `assert 404 == 401`, 10x `404 == 200`, 10x `ValueError: Content-Type text/html` (`response.json()` sur un 404), 7x `404 == 400`, 6x `404 == 204`, 3x `404 == 405`, concurrence `{404} <= {200, 401}`, accès d'un appareil révoqué encore accepté. Pas d'échec d'import : ROUGE par comportement.

Tests modifiés après le commit rouge (`git diff ceac829 6bc9c0f -- backend/apps/accounts/tests`) :
- `authentication_failed` -> `token_not_valid` (2 assertions) : le code reste vérifié, la valeur change avec l'implémentation (format d'erreur unique). N'affaiblit pas.
- `caplog.clear()` : corrige un test qui comptait les WARNING des appels précédents (l'assertion « pas de nouvel événement » devient plus juste). N'affaiblit pas.
- Recherche de `*r2.values()` remplacée par `r2["access"], r2["refresh"]` : `r2.values()` contenait des entiers (`900`). Les jetons restent cherchés. N'affaiblit pas.
- UUID d'appareil exclu du journal d'accès : **affaiblit légèrement** (voir MINEUR 1), justifié et déclaré.
- URLs publiques corrigées : correction d'erreur de test. N'affaiblit pas.

Essai de mutation : `select_for_update` neutralisé (monkeypatch dans `qa_scratch`, supprimé) : le test de concurrence échoue 7 fois sur 8 (`assert 7 <= 1`, `8 <= 1`...) : il est probant. La logique de réutilisation (`compare_digest`), la révocation, le filtre `user_id` et le contrôle d'appareil révoqué sont chacun portés par un test dédié lu dans le diff ; mutmut non lancé (non installé, hors périmètre de temps).

## 2. Résultats automatiques
| Vérification | Commande (dans `backend-api-1`) | Résultat |
|--------------|---------|----------|
| Tests + couverture | `pytest --create-db --deselect apps/core/tests/test_ci_demo_rouge.py --cov --cov-fail-under=90` | 582 passed, couverture 97,90 % (services.py 99 %) |
| Concurrence | `pytest apps/accounts/tests/test_refresh_concurrency.py` x6 | 6/6 verts |
| Lint / format | `scripts/ci_checks.sh lint` | OK (227 fichiers formatés) |
| Typage | `scripts/ci_checks.sh typecheck` | Success, 227 fichiers |
| Sécurité | `scripts/ci_checks.sh bandit` ; `audit` | aucun problème ; aucune vulnérabilité connue |
| Migrations | `scripts/ci_checks.sh migrations` | No changes detected (aucune migration nécessaire : exact) |
| Contrat OpenAPI | `scripts/ci_checks.sh schema` | `openapi/schema.yml` à jour |
| schemathesis / front | non lancés (API non exposée ; hors périmètre) | n/a |

Le test volontairement rouge `apps/core/tests/test_ci_demo_rouge.py` (hérité de `main`) est exclu par `--deselect`, comme dans le handoff. Les affirmations du handoff (582 passed, 98 %, pas de migration) sont exactes.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Refresh utilisé deux fois : 401, refresh issu de la rotation refusé, appareil révoqué | `test_refresh_api.py` (section réutilisation), concurrence | oui |
| Appareil révoqué ne peut plus rafraîchir (logout, révocation à distance, réutilisation) | `test_refresh_api.py`, `test_logout_devices_api.py` | oui |
| Rotation (nouveau `jti`, ancien refus, chaîne de 4) | `test_refresh_api.py` | oui |
| Jeton forgé / mauvaise clé / `alg=none` / expiré / mal typé : 401 sans révocation | `test_refresh_api.py` | oui |
| Jeton d'un autre utilisateur portant l'appareil de la victime : 401 sans révocation | `test_refresh_api.py` | oui |
| Déconnexion | `test_logout_devices_api.py` | oui |
| Révocation d'un appareil depuis un autre | `test_logout_devices_api.py` | oui |
| 404 identique inconnu / mal formé / autre utilisateur | `test_logout_devices_api.py` | oui |
| Access : appareil révoqué, utilisateur inactif, sans claim `device`, autre utilisateur | `test_logout_devices_api.py` | oui |
| Endpoints publics sans jeton et avec mauvais jeton | `test_logout_devices_api.py` | oui |
| Aucun jeton / `jti` / numéro dans les logs | `test_session_secrecy.py` | oui |

Vérifié par code et exploration : `RefreshView` et les vues publiques existantes ont `authentication_classes = []` (un en-tête Authorization invalide ne plante pas) ; seules les vues d'`accounts` (logout, devices) et le défaut `IsAuthenticated` sont protégés ; aucun endpoint n'a changé de visibilité. Algorithme HS256 fixé, `check_configuration` refuse tout autre. La révocation de réutilisation est validée (sortie du bloc `atomic`) avant le 401. Atelier exploratoire (scratch supprimé) : chemins `é`, `%00`, 5000 caractères sur `DELETE /devices/…` : 404 JSON identique ; corps refresh de 100 Ko : 400 propre.

## 4. Problèmes
### [MAJEUR] 1. Un ancien refresh rejoué après une reconnexion OTP sur le même appareil révoque la nouvelle session
- **Où :** `backend/apps/accounts/services.py:238-263` (comparaison `jti` unique par appareil) et `_register_device`.
- **Observé (reproduit) :** login OTP -> A, second login OTP même `device_id` -> B, puis `refresh(A)` : 401, `Device.is_revoked == True`, `refresh(B)` : 401. Documenté dans le handoff (§6 a) mais non couvert par un test qui fixe le comportement.
- **Attendu :** soit un test qui épingle explicitement ce comportement accepté, soit conserver le `jti` précédent pour ne pas tuer la session neuve sur un jeton périmé par reconnexion (un client légitime à deux processus peut le déclencher).
- **Reproduire :** test exploratoire décrit ci-dessus.

### [MAJEUR] 2. Perte de la réponse d'un refresh réussi : reconnexion OTP forcée, sans délai de grâce
- **Où :** `services.py:refresh_session`, handoff §6 et §9.
- **Observé :** un retry réseau après timeout rejoue l'ancien refresh : révocation de l'appareil, nouveau SMS. Risque réel en réseau mobile guinéen, coût SMS.
- **Attendu :** tâche de suivi : contraintes imposées au client (un refresh en vol, pas de retry automatique), mesure terrain, décision sur une grâce courte. À reprendre à la revue front.

### [MINEUR] 1. Test de secret affaibli sur le journal d'accès
`test_session_secrecy.py` (~l.48-55) : le UUID d'appareil n'est plus cherché que hors des lignes contenant `/api/v1/auth/devices/` ou `'path'`, filtre large. Préférable : retirer le UUID du chemin journalisé (ou le masquer dans le middleware) et rétablir l'assertion globale.

### [MINEUR] 2. Test de concurrence non déterministe
`test_refresh_concurrency.py` : sans verrou, il passe 1 fois sur 8 par hasard. Pas flaky avec le code actuel (6/6), mais détecte une régression avec ~87 % de probabilité par exécution. Augmenter les tentatives ou répéter la course.

### [MINEUR] 3. Aucun quota sur logout / devices / DELETE
`views.py` (`throttle_classes = []`) : endpoints authentifiés non limités. Faible risque ; à traiter avec un quota par utilisateur global.

### [MINEUR] 4. Appareils révoqués jamais purgés, pas de maximum d'appareils par utilisateur
Point ouvert déclaré (handoff §9). Tâche Celery de purge à planifier.

### [MINEUR] 5. `DELETE /devices/../x/` renvoie un 404 HTML (pas JSON)
Constaté en exploration ; comportement Django standard hors périmètre, à traiter avec un gestionnaire 404 JSON global.

### [MINEUR] 6. Version du schéma et conflit de fusion
`openapi/schema.yml` reste en 1.0.0 alors que `main` est en 1.0.1 (BE-012) ; conflit de fusion probable sur `version`. Ajout compatible (nouveaux endpoints), pas de changement incompatible. Handoff mentionne « non poussée » alors que la branche l'est : détail.

Choix de conception évalués sans constat : échec ouvert du quota refresh si Redis est HS (raisonnable : jetons protégés par signature/rotation, contrairement à OTP/verify) ; 401 refresh à corps unique (pas d'oracle) ; liste d'appareils sans `refresh_jti` ; identifiant public = `device_id` borné à l'utilisateur ; `securitySchemes.bearerAuth` déclaré et référencé par les 3 opérations protégées ; `.env.example` à jour ; commits en français, `test` avant `feat`, aucun secret, aucun fichier hors périmètre ni code mort constaté.

## 5. Tâches de suivi proposées
- Statuer sur MAJEUR 1 (jti précédent ou test d'épinglage) et MAJEUR 2 (grâce / contraintes client) avant la revue front.
- Retirer le UUID du journal d'accès et restaurer l'assertion globale (MINEUR 1).
- Purge des appareils révoqués, quota des endpoints authentifiés, 404 JSON global.
- Réconcilier la version du schéma lors de la fusion avec `main`.
