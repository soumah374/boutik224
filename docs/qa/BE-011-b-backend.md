# Rapport QA BE-011-b – backend

**Date :** 2026-12-22
**Commit examiné :** b9b222c (tête de `fix/BE-011-b-metriques-multiprocess`), 13 commits propres : `git log fix/BE-011-a-sms-arriere-plan..HEAD` (ea2c5ab à b9b222c)
**VERDICT : REJETÉ** (verdict conditionné aux fusions de BE-005-a puis BE-011-a, dont cette branche est empilée)
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| m1/m2 chiffres ASCII, plafonds 32/16/300 | 637fe6e | d581090 | oui |
| m2 nombre démesuré (> 4300 chiffres) | f006d7a | 6eeea29 | oui |
| m3 TTL du jeton Fernet (`decrypt(ttl=)`, `stale`) | f409d35, ed3e47c | 206c67a | oui |
| M-1/M-2 métriques multi-processus, compose | d44911f | 044475f | oui |
| m4 `.env.example` | 0ecc78d | bebb17b | oui |
| 3 tests « en processus » (`prepare_directory`, `main`, collecteur) | b9b222c (commit docs) | 044475f (antérieur) | non, voir m-4 |

Preuve d'échec initiale présente et cohérente : oui. Rejouée par moi dans des worktrees jetables aux commits test : 637fe6e = 10 failed / 12 passed ; f006d7a = 1 failed ; ed3e47c = 7 failed / 17 passed ; d44911f = 16 failed, 8 passed, 1 error ; 0ecc78d = 11 failed / 1 passed. Chiffres identiques au handoff, échecs sur assertions (pas d'erreur d'import).

Jugement des tests verts d'emblée :
- 8 tests multiprocess de d44911f : caractérisation de `django-prometheus` déjà capable d'agréger (somme de compteurs, jauge, accès restreint, dossier absent). Acceptable, mais deux d'entre eux (`test_missing_worker_directory_is_ignored`, accès restreint avec dossiers supplémentaires) passaient pour une raison triviale avant le correctif. Mutations plus bas : ils protègent bien le nouveau code.
- 2 tests `expiration` AMQP (m3) : verts d'emblée parce que le comportement existait. L'affirmation du développeur est EXACTE (voir §4, m3) : mon constat d'origine était faux sur ce point, je le corrige.
- 3 tests de b9b222c : ajoutés après le code, dans un commit `docs(handoff)`, pour la couverture. Les comportements étaient déjà couverts par les tests en sous-processus. MINEUR (m-4).

Mutation (copie jetable du HEAD, 14 mutants, tests ciblés) : 13 tués ; 1 survivant.
Tués : retrait du contrôle `..` ; `child_exit` sans `mark_process_dead` ; dossiers supplémentaires ignorés ; plafond workers 64 ; `decrypt` sans TTL ; `stale` renvoyé en `invalid` ; contrôle d'accès de `/metrics` supprimé ; nettoyage sans suppression ; refus de la racine retiré ; `on_starting` vidé ; `setdefault` remplacé par `get` ; garde « plus de 9 chiffres » ; regex `\d` à la place de `[0-9]`.
**Survivant : `accumulate=True` remplacé par `accumulate=False`** dans `MultiDirectoryCollector.collect` : les 29 tests restent verts (voir M-1).
Tests existants modifiés : `test_gunicorn_config.py::load` (2 lignes `setenv`/`delenv` de `PROMETHEUS_MULTIPROC_DIR`) : aucune assertion modifiée, simple isolation d'environnement, sans affaiblissement. Aucun skip/xfail.

## 2. Résultats automatiques
Environnement : conteneur de l'image locale `be002a-api`, worktree monté (dépôt entier, pour le test du schéma), PostGIS et Redis dédiés (réseau et noms propres), tout supprimé ensuite.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov --cov-fail-under=90` | 1043 passed en 121 s ; couverture 98,51 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 262 fichiers formatés |
| Typage | `mypy .` | Success, 262 fichiers |
| Sécurité | `bandit -c pyproject.toml -r . -q` | aucun problème (`pip-audit` non lancé : aucune dépendance modifiée) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` avec `openapi/schema.yml` | valide ; identique |
| Pile compose | `docker compose -p qa011bc up -d --build` (ports distincts, override pour fournisseur SMS en échec) | voir §5 |
| Bundle / Lighthouse / Playwright | — | sans objet (backend) |

## 3. Couverture des constats de BE-011-a
| Constat | Test qui le couvre | OK |
|---------|--------------------|----|
| M-1 : `/metrics` agrégé sur 3 workers | `test_three_gunicorn_workers_serve_one_aggregated_metrics_page` (variable fournie par le test) | **non** : la configuration par défaut est cassée, voir B-1 |
| M-1 : jauges avec `multiprocess_mode` | `test_every_gauge_declares_its_multiprocess_mode` | oui (contournable, m-1) |
| M-1 : `on_starting`, `child_exit` | `test_master_start_...`, `test_worker_exit_removes_its_live_gauge...` | oui (mutants tués) |
| M-2 : compteur du worker exposé par l'API | `test_worker_counter_is_exposed_by_the_api_metrics`, `..._added_up`, `..._same_pid_..._does_not_collide`, tests compose | oui, vérifié en réel (§5) |
| M-2 : remise à zéro sûre | `test_clear_tool_*` | oui sauf m-2 |
| m1/m2 : ASCII, plafonds, très grands nombres | `test_gunicorn_config.py` (paramétrés) | oui |
| m3 : TTL du jeton, `stale` sans erreur | `test_otp_token_ttl.py`, `test_crypto.py` | oui |
| m4 : `.env.example` | `test_env_example.py` | oui, mais le texte décrit un comportement faux (B-1) |

## 4. Problèmes
### [BLOQUANT] B-1 : avec la configuration par défaut de gunicorn, le mode multiprocess n'est PAS activé et `/metrics` est vide
- **Où :** `backend/gunicorn.conf.py:22-24` (imports) puis `:50-52` (`os.environ.setdefault(PROMETHEUS_MULTIPROC_DIR, ...)`).
- **Observé :** `prometheus_client` choisit sa classe de valeurs (`MutexValue` en mémoire ou `MultiProcessValue` sur fichiers) à l'import du paquet. Or `gunicorn.conf.py` importe `prometheus_client` (ligne 22) et `apps.core.prom_multiproc` (ligne 24, qui importe `prometheus_client.metrics_core`) AVANT de définir la variable. Le maître gunicorn a donc déjà figé `MutexValue` quand la variable est posée ; les workers héritent de ce module. Conséquence : les workers n'écrivent aucun fichier, mais `/metrics` (qui voit `PROMETHEUS_MULTIPROC_DIR` défini) lit le dossier vide. Toutes les métriques de l'API disparaissent, y compris `boutik_quota_reached_total` : c'est PIRE que l'état de BE-011-a (une réponse mono-processus au hasard). Le correctif annoncé de M-1 (« gunicorn.conf.py définit la variable avant le fork », handoff §5 et `.env.example`) ne fonctionne donc que si l'exploitant fournit lui-même la variable avant le démarrage du processus. Le test `gunicorn_server` la fournit dans l'environnement du sous-processus et la vérification réelle du handoff aussi : le chemin par défaut n'a jamais été exercé ; `test_gunicorn_enables_multiprocess_mode_by_default` ne contrôle que la présence de la variable, pas le mode de `prometheus_client`.
- **Attendu :** sans variable fournie, 3 workers gunicorn écrivent des fichiers `counter_<pid>.db` et `/metrics` les agrège (variable posée avant tout import de `prometheus_client`, ou défaut fixé autrement, p. ex. dans le Dockerfile), plus un test qui lance gunicorn SANS `PROMETHEUS_MULTIPROC_DIR` dans l'environnement.
- **Reproduire** (conteneur de l'image backend, dépôt monté en `/app`) : `GUNICORN_WORKERS=3 gunicorn -c gunicorn.conf.py config.wsgi:application`, puis 60 requêtes `GET /health/live/` et `GET /metrics`.
  Mesuré : réponse de `/metrics` de 0 octet, 0 ligne `django_http_*`, `ls /tmp/boutik-prometheus-multiproc` vide. Un `post_fork` de diagnostic affiche `env=/tmp/boutik-prometheus-multiproc valueclass=MutexValue`.
  Même conteneur avec `-e PROMETHEUS_MULTIPROC_DIR=/tmp/mpx` : 121,0 puis 122, 123, 124 requêtes GET aux 4 lectures, 6 fichiers `counter_*/histogram_*.db` pour 3 workers : le mécanisme est bon, c'est l'ordre d'initialisation du défaut qui est faux.
- **Remarque :** `docker compose` (runserver) n'est pas touché : le compose fournit la variable dans l'environnement du conteneur. Le défaut concerne l'image de production (CMD du Dockerfile) et la documentation de `.env.example` (« gunicorn le définit seul »).

### [MAJEUR] M-1 : l'agrégation des histogrammes (buckets cumulés) n'est testée par aucun test
- **Où :** `backend/apps/core/prom_multiproc.py` (`MultiProcessCollector.merge(files, accumulate=True)`).
- **Observé :** le mutant `accumulate=False` laisse 29 tests verts. Avec ce mutant, les `*_bucket` de `django_http_requests_latency_seconds` et `django_db_query_duration_seconds` ne seraient plus cumulatifs : format Prometheus invalide, quantiles faux, sans qu'aucun test ne le détecte. Le handoff affirme « histogrammes cumulés » sans test.
- **Attendu :** un test qui observe un histogramme dans deux processus et vérifie les buckets cumulés et `_count`/`_sum` agrégés.
- **Vérification réelle (OK avec la variable fournie) :** buckets 0,01 → 0 ; 0,05 → 4 ; 0,1 → 47 ; +Inf → 120, croissants.

### [MINEUR] m-1 : le test AST des jauges est contournable
`test_metrics_multiprocess.py:122` teste `getattr(node.func, "id", "") == "Gauge"` : `prometheus_client.Gauge(...)` (nœud `Attribute`) ou un alias d'import échappent au contrôle. Tester aussi `node.func.attr`.

### [MINEUR] m-2 : `prepare_directory` supprime tout `*.db`, suit les liens symboliques et plante sur un dossier `x.db`
- **Où :** `prom_multiproc.py:61-66`. Mesuré dans le conteneur : un lien `/tmp/lnk -> /tmp/victim` est suivi et `/tmp/victim/data.db` supprimé ; un dossier nommé `sub.db` fait lever `IsADirectoryError` (traceback, code non nul, démarrage du service refusé). Les refus de `/`, des chemins relatifs, de `..`, `//`, `/proc/self/root` fonctionnent.
- **Attendu :** ne supprimer que les noms de prometheus_client (`counter_<pid>.db`, `gauge_<mode>_<pid>.db`, `histogram_<pid>.db`, `summary_<pid>.db`) et ignorer les non-fichiers. Risque limité à une variable mal renseignée (SQLite posé dans le même dossier).

### [MINEUR] m-3 : course entre le nettoyage du worker et un scrape
`prometheus_client` ne tolère la disparition d'un fichier entre le `glob` et la lecture que pour les jauges `live*` (`_read_metrics`) : si le worker redémarre (dossier vidé) pendant qu'un scrape de l'API lit ses fichiers `counter_*`, `/metrics` répond 500 pour cette lecture. Non reproduit (fenêtre étroite), lu dans le code. À absorber dans `MultiDirectoryCollector` (retenter ou ignorer `FileNotFoundError`). Corollaire : l'avertissement `metrics_directory_missing` est journalisé à chaque scrape tant que le worker n'a pas démarré, sans le chemin concerné.

### [MINEUR] m-4 : trois tests ajoutés après le code, dans un commit `docs(handoff)`
b9b222c ajoute `test_prepare_directory_in_process`, `test_main_in_process`, `test_collector_skips_missing_directories` après coup pour que la couverture voie des chemins déjà couverts en sous-processus. Reconnu par le développeur ; sans conséquence sur la qualité (mutants tués) mais hors discipline (test avant code, commit `test(...)`).

### [MINEUR] m-5 : `.env.example` annonce un comportement faux
Les lignes « gunicorn le définit seul (dossier temporaire) » (`.env.example`) deviennent vraies seulement après correction de B-1 ; à relire alors. Le conflit attendu avec BE-001-a (réécriture de `.env.example`) reste à résoudre à la fusion (garder les deux blocs) ; `test_env_example.py` protège les variables.

### Corrections de mon constat m3 de BE-011-a (le développeur a raison)
Mon constat « pas de TTL de message RabbitMQ » était inexact. Vérification réelle sur RabbitMQ 3.13 (pile compose, worker arrêté, demande OTP puis lecture du message dans la file par l'API de gestion) : propriété AMQP `expiration = '300000'` (ms, soit `OTP_TTL_SECONDS` = 300) et en-tête `expires` ISO ; ni numéro ni code dans le corps. Le correctif apporté (vérification du TTL du jeton Fernet côté tâche, `stale` silencieux, `TokenExpiredError` distincte de `DecryptionError`) reste utile : défense en profondeur, bien testée (mutants tués).

## 5. Vérification réelle
Pile compose sous le projet `qa011bc` (ports 8611, 5611, 6611, 5691), fournisseur SMS `aggregator` pointé sur `https://127.0.0.1:9` (refus de connexion, aucun appel externe), `OTP_SMS_RETRY_DELAY=0,2` :
- Les 5 services démarrent. Dossiers : API `/tmp/prometheus-api` (counter_10, histogram_10) et worker `/prometheus/worker` (counter_1 = PID 1 grâce à `exec`, counter_18, histogram_18) sur le volume nommé ; PID identiques entre conteneurs sans collision.
- Volume `metrics-worker` en lecture seule côté API : `touch /prometheus/worker/x` donne « Read-only file system ».
- `POST /api/v1/auth/otp/` : 202. Journal du worker : `otp_sms_retry` x2 puis `otp_sms_failed`. `GET /metrics` de l'API : `boutik_otp_sms_failed_total 1.0` (M-2 résolu avec runserver + variable explicite).
- Redémarrage du worker (`docker compose restart worker`) : dossier vidé au démarrage, compteur à 0,0 sur l'API, fichiers recréés ; pas d'erreur. Le nettoyage de l'API ne touche que son propre dossier (le volume du worker y est en lecture seule) : les fichiers du worker vivant ne sont pas effacés.
- gunicorn 3 workers hors compose, variable fournie : agrégation correcte (121,0 / 122 / 123 / 124 GET, 6 fichiers, buckets cumulés). Même test SANS variable : échec, voir B-1.
- Accès : 403 hors réseau autorisé et 404 si désactivé couverts par les tests (mutant « contrôle supprimé » tué).
- Non vérifié : bascule multi-machines (limite documentée au handoff), pip-audit.

## 6. Tâches de suivi proposées
- Corriger B-1 (poser la variable avant l'import de `prometheus_client` dans `gunicorn.conf.py`, ou la fixer dans le Dockerfile/l'environnement du conteneur) et ajouter un test sans variable d'environnement qui contrôle réellement l'écriture des fichiers par 3 workers ; relire `.env.example`.
- Ajouter le test des histogrammes cumulés (M-1) ; durcir le test AST (m-1) ; restreindre les noms supprimés et ignorer les non-fichiers (m-2) ; absorber `FileNotFoundError` à la collecte (m-3).
- Après correction : relancer la suite complète, la vérification gunicorn sans variable, puis fusionner dans l'ordre BE-005-a, BE-011-a, BE-011-b (résoudre le conflit `.env.example` avec BE-001-a).


---

# Seconde revue (2026-12-22)

**Commit examiné :** 22f934c (tête de `fix/BE-011-b-metriques-multiprocess`) ; commits de reprise : 26d6147, abbadab, 103c233, aca9526, 1217b05, ce4e6dc, 22f934c (comparés à `origin/fix/BE-011-a-sms-arriere-plan`).
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (m-4, reconnu, non corrigé)
Fusion conditionnée à celles de BE-005-a puis BE-011-a (branche empilée).

## Discipline TDD (reprise)
| Point | Commit test | Commit fix | Échec rejoué sans correctif |
|-------|-------------|------------|------------------------------|
| B-1 | 26d6147 | abbadab | 3 failed (`MutexValue prometheus_client.values`), identique au handoff |
| M-1 | 103c233 (test seul) | sans objet | vert d'emblée, mutant `accumulate=False` tué (voir mutations) |
| m-2, m-3, m-5 | aca9526 | 1217b05 | 8 failed en 0,63 s (assertions de comportement) |
| m-1 | ce4e6dc (test seul) | sans objet | test seul ; mutant de détection testé par le développeur |

Ordre `test` puis `fix` respecté pour tous les comportements corrigés. Aucun test existant modifié, aucun skip/xfail.

Mutations sur une copie jetable du HEAD (suites `test_metrics_multiprocess.py` et `test_prom_multiproc_hardening.py`, plus `test_gunicorn_default_metrics.py`) : 7 mutants, 7 tués : `accumulate=False` ; suppression de `islink` ; suppression de `isfile` ; regex de noms remplacée par `True` ; `COLLECT_ATTEMPTS = 1` ; `directory` retiré du journal ; import de `prometheus_client` avant le `setdefault` dans `gunicorn.conf.py` (3 tests échouent).

## Résultats automatiques (conteneur `be002a-api`, PostGIS et Redis dédiés `qa011b2-*`, supprimés ensuite)
| Vérification | Résultat |
|--------------|----------|
| `pytest --create-db --cov --cov-fail-under=90` | 1060 passed en 141 s ; couverture 98,55 % |
| `ruff check .` ; `ruff format --check .` | OK ; 264 fichiers formatés |
| `mypy .` | Success, 264 fichiers |
| `bandit -c pyproject.toml -r . -q` | aucun problème |
| `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | aucun endpoint touché ; schéma non modifié |

## Statut des points du premier rapport
| Point | Statut | Preuve |
|-------|--------|--------|
| B-1 | RÉSOLU | `gunicorn.conf.py:20-26` pose la variable avant tout import ; imports différés dans `on_starting` et `child_exit`. Vérification réelle : gunicorn, 3 workers, SANS `PROMETHEUS_MULTIPROC_DIR` (0 variable dans l'environnement). 60 GET `/health/live/` puis 3 lectures de `/metrics` : GET = 61, 62, 63 (agrégé entre workers, croissant), 6 fichiers `counter_/histogram_<pid>.db` pour 3 PID. Avant correctif : réponse vide |
| M-1 | RÉSOLU | `test_histogram_buckets_are_cumulative_and_summed_across_processes` ; le mutant `accumulate=False` est tué |
| m-1 | RÉSOLU | détecteur AST couvre `Gauge`, `prometheus_client.Gauge`, alias (ce4e6dc) |
| m-2 | RÉSOLU | `prom_multiproc.py:30-34, 56-72` : liens symboliques refusés, noms restreints (`METRIC_FILE_NAME`), non-fichiers ignorés ; mutants tués |
| m-3 | RÉSOLU | `prom_multiproc.py:82-90` : relecture jusqu'à 3 fois, journal `metrics_files_vanished` sans 500 ; avertissement avec le champ `directory` |
| m-5 | RÉSOLU | `.env.example` décrit le défaut réel, test `test_env_example_states_the_real_default_directory` |
| m-4 | NON TRAITÉ, accepté | 3 tests ajoutés après le code dans un commit `docs(handoff)` ; historique non réécrit (c'est légitime). Les mutants correspondants sont tués : MINEUR, sans effet sur la qualité |

## Régression
Aucune : suite complète verte (1060), `/metrics` mono-processus inchangé quand la variable est absente (chemin `ExportToDjangoView`), hooks gunicorn testés.

## Suivi
- m-4 : à noter pour la discipline, aucune action.
- Fusionner dans l'ordre BE-005-a, BE-011-a, BE-011-b ; résoudre le conflit attendu sur `.env.example` avec BE-001-a (garder les deux blocs ; `test_env_example.py` protège les variables).
- Non vérifié : `pip-audit` (aucune dépendance modifiée), bascule multi-machines (limite documentée).
