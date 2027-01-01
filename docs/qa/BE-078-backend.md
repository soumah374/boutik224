# Rapport QA BE-078 – backend

**Date :** 2027-01-01
**Commit examiné :** e0072ba (contre-vérification, voir « Contre-vérification du 2027-01-01 » en fin de rapport). Première revue : a4c2216, base 55e5c67.
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3 (à e0072ba)

> Première revue, sur a4c2216 : APPROUVÉ, 0 BLOQUANT · 1 MAJEUR · 7 MINEUR. Les sections 1 à 6 ci-dessous la décrivent telle quelle ; le MAJEUR est corrigé depuis.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Partage, contrôle du total, workflow | d5d4409 | 73da57e | oui |
| Poids selon l'usage de la base | 23c79d4 | c1713cb | oui |
| Tests instables | 5f6bbae (tests et aides de test seuls) | sans objet | sans objet |

Rouge initial rejoué : d5d4409 donne 2 erreurs de collecte et « 13/93 en échec » pour le script ; 23c79d4 donne 1 échec sur 40. Conforme au handoff. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
Exécutés sur une copie `git archive` de a4c2216 dans `be078-run`.

| Vérification | Résultat |
|--------------|----------|
| Suite entière, quatre parties simultanées | 1 474 + 2 907 + 1 310 + 1 525 = **7 216 exécutés pour 7 216 collectés** (dont 2 ignorés), aucun échec ; 542 s (machine chargée par les mutations lancées en même temps) |
| Couverture combinée | **99 %** (15 266 instructions, 150 non couvertes) ; `ci/shards.py` 98 %, `ci/shard_check.py` 96 % |
| `ci/tests` et `test_log_helpers.py` | 60 passés |
| Lint, format, typage, bandit, migrations | sans erreur |
| Schéma OpenAPI régénéré | identique ; ni `openapi/`, ni `uv.lock`, ni `pyproject.toml`, ni `Makefile` modifiés |
| `pip-audit` | non rejoué (réseau) ; vert sur la CI à 2ec7e6e |
| Front (bundle, Lighthouse, Playwright) | sans objet |

### CI de la PR #99 (run 53070613151, commit 2ec7e6e)
| Job | Durée du job | pytest | Tests |
|-----|--------------|--------|-------|
| Partie 1/4 | 4 min 18 | 188 s | 1 450 |
| Partie 2/4 | 3 min 55 | 173 s | 2 939 (dont 2 ignorés) |
| Partie 3/4 | 4 min 19 | 202 s | 1 296 |
| Partie 4/4 | 5 min 08 | 245 s | 1 511 |
| Total et couverture | 59 s | | 7 196 pour 7 196, 99 % |
| Auto-test | 9 min 48 (dont environ 8 min de préparation, miroir apt lent) | | |

Run complet : 10 min 09, dicté par l'auto-test. Sans lui, environ 6 min 20. Marge sous les 20 min par partie : près de quatre fois ce jour-là.

## 3. Couverture des critères d'acceptation
| Critère | Vérification | OK |
|---------|--------------|----|
| 1. Quatre parties, environ 5 min, marge | matrice, services par partie ; 3 min 55 à 5 min 08 sur la CI | oui |
| 2. Aucun test perdu | `test_shard_check.py`, `test_shards.py`, attaques ci-dessous | oui |
| 3. Déterministe, équilibré, par fichier | `test_shards.py` | oui |
| 4. Couverture combinée, 90 %, mesure manquante = échec | auto-test (d) ; mesure absente ou vide refusée, mesure corrompue acceptée (MAJEUR) | oui, avec réserve |
| 5. `backend-ci-ok` unique | `test_ci_scripts.sh` (95 cas verts sur la CI), lecture du workflow | oui |
| 6. `pytest`, `make test`, `make check` inchangés | greffon inactif sans variable, ou variable vide ; `Makefile` inchangé | oui |
| 7. Épinglage, droits, secrets | voir § Sécurité | oui |
| 8. Échec lisible | `test_shards.py` (annotations, résumé) | oui |

### Attaques contre le contrôle (vrai greffon et vrai `ci_checks.sh`, projet jetable)
| Cas | Résultat |
|-----|----------|
| Partie absente ; manifeste absent | rouge |
| Partie vide (moins de fichiers que de parties) | rouge (code 5) |
| `pytest.exit(returncode=0)` en cours de partie (la partie sort en 0) | rouge : aucun test exécuté, total différent |
| `os._exit(0)` en cours de partie (la partie sort en 0) | rouge : manifeste absent |
| `KeyboardInterrupt` ; test qui retire son voisin de la session | rouge |
| Paramétrage aléatoire ; nombre de cas variable d'un processus à l'autre | rouge : collecte différente |
| Erreur de collecte dans une seule partie ; module sauté dans les parties seulement | rouge |
| `PYTEST_ADDOPTS=-k` ou `--deselect` | rouge : collecte de référence illisible |
| Hook qui inverse l'ordre après le partage | vert, tous les tests exécutés (correct) |
| Test en échec | partie en code 1 et contrôle rouge |
| `BOUTIK_TEST_SHARD` mal formé (`abc`, `0/4`, `5/4`, espaces) | code 4, message clair |
| Mesure 2 corrompue ou tronquée | `coverage combine` continue ; rouge seulement si le seuil n'est plus atteint |

Un test sauté compte comme exécuté, et une exclusion posée dans la configuration (`--ignore`, `collect_ignore`) réduit à la fois les parties et la référence. C'était déjà vrai avant BE-078.

### `backend-ci-ok`
- Une partie rouge, annulée ou sautée donne un seul résultat de matrice non vert ; `coverage` est alors sautée alors qu'elle est attendue : rouge.
- PR sans backend ou de documentation : détection `false`, tout est sauté volontairement : vert.
- Détection en échec : rouge.
- Lundi : `tests`, `coverage`, `audit` et l'auto-test sont attendus.
- `continue-on-error` ou `|| true` sur une partie reste rattrapé par le manifeste (lecture du code ; `test_ci_scripts.sh` ne les voit pas).

### Relance et mesures d'une exécution précédente
Une partie rouge n'envoie rien (l'étape d'envoi est sautée). Les mesures des parties vertes d'une tentative précédente portent sur le même commit. Non déclenché réellement (lecture du workflow).

### Sécurité du pipeline
- `upload-artifact@cf430e03…` est bien la version publiée v7.0.2, `download-artifact@9000827c…` la v8.0.2 (étiquette, version et signature vérifiées par `gh api`).
- `contents: read` seul, `persist-credentials: false` partout, aucun secret.
- Artefacts : manifestes (identifiants de tests, durées) et mesures de couverture, environ 500 Ko compressés par partie, conservés 3 jours. Contenu produit localement : ni jeton JWT ni chemin personnel ; les numéros et adresses présents dans les identifiants paramétrés viennent du code des tests. Les artefacts de la CI n'ont pas été téléchargés.
- Annotations : identifiants échappés (`%`, retours à la ligne) ; aucun nom de branche ni titre de PR interpolé dans un script.

### Les tests instables corrigés
Avec empreintes, millisecondes des journaux et microsecondes des dates forcées, les fichiers modifiés donnent **16 échecs avant, 1 après** ; ce dernier échoue à l'identique avant et après (comparaison de dictionnaires perturbée par le forçage, pas une recherche de fuite). Le chiffre de 24 annoncé n'a pas été reproduit tel quel (mon forçage est différent). Aucune assertion supprimée ; `records_text` ajoute même `args` et la trace là où ils manquaient.

Mutations : une fuite ajoutée dans `request_otp` (copie), 103 tests OTP, nombre d'échecs avant → après.

| Forme de la valeur fuitée | Journal | Redis |
|---------------------------|---------|-------|
| Code en clair | 10 → 10 | 5 → 5 |
| Code dans un jeton alphanumérique | 9 → 9 | 5 → 5 |
| Code dans 32 hexadécimaux | 10 → 1 | 5 → **0** |
| Code dans un UUID | 9 → **0** | 5 → **0** |
| Code en fraction de seconde d'une date | 9 → **0** | 5 → **0** |
| Code dans `datetime.datetime(…)` | 10 → 1 | 5 → **0** |
| Code après `0x` | 10 → 1 | 5 → **0** |
| Numéro dans 32 hexa, une date ou un UUID | 11 → 3 | 5 → 2 |

Le numéro en clair dans un champ de journal n'échouait ni avant ni après : les filtres de masquage le retirent (pas une fuite).

## 4. Problèmes

### [MAJEUR] Une mesure de couverture corrompue est écartée sans échec
- **Où :** `backend/ci/shard_check.py:81-83` (seule la taille est vérifiée) ; `backend/scripts/ci_checks.sh:57` (`coverage combine` saute le fichier avec un `CoverageWarning` et sort en 0).
- **Observé :** sur les vraies mesures de la suite, `coverage.2` remplacé par un contenu illisible : `tests-combine` sort en **code 0**, « Combined 3 files, 1 file errored », total 93 %. Sans l'une quelconque des quatre mesures, le total reste entre 93 et 95 % : le seuil de 90 % ne rattrape rien.
- **Attendu (critère 4) :** échec si une mesure manque, y compris parce qu'elle est illisible.
- **Reproduire :** après les quatre parties, `printf garbage > shard-results/coverage.2 && scripts/ci_checks.sh tests-combine; echo $?`.
- **Pourquoi pas BLOQUANT :** tous les tests restent comptés par les manifestes, une mesure absente ou vide est bien refusée, et une corruption sans échec de la partie est très improbable (le transfert des artefacts est contrôlé par empreinte).
- **Piste :** dans `_check_part`, ouvrir la mesure (`CoverageData(...).read()`) et exiger des fichiers mesurés ; test avec un contenu illisible (les tests actuels écrivent `b"data"` comme mesure valide, à adapter).

### [MINEUR] `without_noise` a des angles morts
- **Où :** `backend/apps/core/tests/log_helpers.py:39-45`.
- **Observé :** voir le tableau de mutations. La fraction de seconde (`\d+`) n'est pas bornée, et l'aide s'applique à tout le contenu de Redis.
- **Attendu :** retirer le moins possible. Les formes en cause sont artificielles (aucune n'est produite par le code actuel), d'où la gravité.
- **Piste :** borner la fraction à `\d{1,6}` ; dans `all_redis_content`, ne retirer que les empreintes et UUID des positions connues (clés).

### [MINEUR] L'étape `tests` n'est plus vérifiée par la CI
- **Où :** `backend/scripts/ci_selftest.sh:62-77`, `backend/scripts/ci_checks.sh:33-37`.
- **Observé :** `|| true` ajouté à `step_tests` : `test_ci_scripts.sh` reste vert, et l'auto-test délégué ne lance plus cette étape. Avant, le test rouge injecté l'aurait détecté sur la CI.
- **Portée :** `step_tests` ne sert plus qu'à `ci_checks.sh tests|all` et à l'auto-test local ; `make check` ne l'utilise pas.
- **Conséquence liée :** la suite ne tourne plus en un seul processus sur la CI ; une dépendance entre fichiers ne se verrait qu'avec `make test`.
- **Piste :** en mode délégué, lancer aussi `step_tests` sur le seul test rouge (en acceptant des arguments).

### [MINEUR] Limite de 10 min du job de couverture trop juste
- **Où :** `.github/workflows/backend.yml:167`.
- **Observé :** sur ce run même, la préparation de l'auto-test a pris environ 8 min (apt). La même lenteur sur `coverage`, qui installe les mêmes bibliothèques, frôlerait la limite : rouge sans défaut.
- **Piste :** 20 min, comme les parties.

### [MINEUR] En local, une mesure d'un ancien découpage est combinée
- **Où :** `backend/scripts/ci_checks.sh:47-57` (seuls les fichiers de la partie lancée sont effacés ; le motif `coverage.[0-9]*` prend tout).
- **Observé :** un `coverage.9` resté dans `shard-results/` est ajouté au total (« Combined 5 files »). Sans effet sur la CI (dossier neuf).
- **Piste :** ne combiner que `coverage.1` à `coverage.n` des manifestes.

### [MINEUR] `test_ci_scripts.sh` laisse passer certains affaiblissements du workflow
- **Observé :** `continue-on-error: true`, `|| true`, `if: false` sur les parties, motif de téléchargement restreint : script vert. `shard_check` ou l'envoi des mesures rattrape ces cas sur les parties ; un `continue-on-error` sur le job `coverage` ne serait rattrapé par rien (lecture).
- **Piste :** un cas refusant `continue-on-error` dans tout le workflow.

### [MINEUR] « Re-run failed jobs » après 3 jours
- **Où :** `.github/workflows/backend.yml:158`.
- **Observé (déduit, non déclenché) :** les artefacts des parties vertes ont expiré ; le contrôle sera rouge (échec fermé). Il faudra tout relancer. Une ligne dans le handoff suffit.

### [MINEUR] Handoff à mettre à jour
- **Où :** `docs/handoffs/BE-078.md` § 4 et § 8.
- **Observé :** durées réelles de la CI absentes, total de 7 111 périmé (7 216 à a4c2216), pas de sortie rouge pour 5f6bbae.

## 5. Contrôles non faits
- CI sur a4c2216 (non poussé).
- Relances réelles (`re-run failed jobs`), run planifié du lundi, vraie annotation d'un échec sur GitHub.
- Suite entière en un seul processus (`make test`, `make check`).
- `pip-audit`, `actionlint`, protection de la branche `main`.
- Forçage du hasard sur la suite entière : fait sur les fichiers modifiés et 23 fichiers voisins seulement.

## 6. Tâches de suivi proposées
- BE-078-a : refuser une mesure de couverture illisible (MAJEUR), avec les MINEUR du pipeline (étape `tests`, limite du job, mesures anciennes, `continue-on-error`).
- BE-078-b : resserrer `without_noise`.

---

## Contre-vérification du 2027-01-01 – commit e0072ba

Périmètre : `git diff 4dd8b2b..e0072ba`. Tests ciblés sur des copies dans `be078-run` ; suite complète vue sur la CI.

**Verdict : APPROUVÉ** · 0 BLOQUANT · 0 MAJEUR · 3 MINEUR.

### CI de la PR #99 sur e0072ba (run 53076607381) : verte
| Job | Durée du job | pytest | Tests |
|-----|--------------|--------|-------|
| Partie 1/4 | 5 min 19 | 250 s | 1 387 |
| Partie 2/4 | 4 min 18 | 199 s | 2 960 (dont 2 ignorés) |
| Partie 3/4 | 4 min 49 | 216 s | 1 355 |
| Partie 4/4 | 4 min 28 | 207 s | 1 543 |
| Total et couverture | 39 s | | **7 245 exécutés pour 7 245 collectés, 99 %** (15 281 instructions, 150 non couvertes) |
| Auto-test | 2 min 22 | | `SELFTEST OK` |

Run complet : 6 min 24. `backend-ci-ok` vert.

### Points de la revue
| Point | État | Preuve |
|-------|------|--------|
| MAJEUR, mesure de couverture illisible | **corrigé** | voir ci-dessous |
| `without_noise` | **corrigé**, limites acceptables | 22 mutations sur 22 : même nombre d'échecs qu'avant BE-078 |
| Étape `tests` non vérifiée | **corrigé** | avec `\|\| true`, `test_ci_scripts.sh` échoue et l'auto-test délégué signale « étape tests rouge détectée (code 0) » |
| Limite du job de couverture | **corrigé** | 15 min, vérifiée par le script |
| Mesure d'un ancien découpage | **corrigé** | `coverage.9` refusée avec l'invitation à supprimer le dossier |
| `continue-on-error` | **corrigé** | refusé sur un job comme sur une étape |
| `\|\| true` et autres affaiblissements du workflow | partiellement | voir n2 |
| « Re-run failed jobs » après 3 jours, handoff | documentés | handoff § 4 et § 8 |

**Mesures abîmées.** Vide, illisible, tronquée, base valide sans donnée, dossier à la place : code 1. Sur les vraies mesures de la suite, 35 variantes (troncatures, pages effacées ou altérées) : 22 refusées ; les 13 acceptées donnent exactement le total de référence (98,64 %), donc aucune donnée perdue. Une copie de la mesure 1 à la place de la 2 passe le contrôle et n'est rattrapée que par le seuil (cas artificiel). Le refus sur « errored » à la combinaison est éprouvé par `test_ci_scripts.sh`.

**Fuites.** Code ou numéro en clair, dans un jeton, 32 hexadécimaux, UUID, fraction de date, `datetime(…)` ou après `0x`, dans un journal et dans Redis : tout est de nouveau détecté. Reste invisible, comme l'écrit le handoff, une valeur placée exactement à une position connue au même format : acceptable.

**Hasard forcé** (empreintes, UUID, millisecondes, dates), fichiers modifiés par BE-078 : **24 échecs avant BE-078, 5 à e0072ba**. Détail des 5 :
- `test_otp_async_sms.py:137` et `:235`, `test_otp_dev_log.py:60` : assertions sur du texte brut, non modifiées par BE-078, échecs identiques à a4c2216. Il faut 9 chiffres précis dans un identifiant : risque réel négligeable.
- `test_sms_initiate.py:44` : égalité de dictionnaires perturbée par mon forçage des dates, pas un test de fuite.
- `test_otp_challenge.py:403` : voir n3.

**Tests et ordre.** Aucun test affaibli : la fausse mesure `b"data"` devient une vraie mesure, et les cas de l'aide exigent désormais que la même forme reste visible hors de sa position. Ordre respecté : cbec591 avant 5bf14a6, e95641e avant cb9436c. Rouges rejoués : cbec591 (4 échecs ; script 5/104), e95641e (`ImportError` sur `without_redis_noise`). 89 tests de `ci/tests` et de l'aide passés ; 104 cas du script passés.

### Nouveaux points (MINEUR)

#### n1. Une grosse mesure endommagée donne une trace Python
- **Où :** `backend/ci/shard_check.py:71-78`.
- **Observé :** `data.read()` peut lever `sqlite3.DatabaseError` (« database disk image is malformed »), qui n'est pas une `CoverageException` : 2 des 35 variantes. Le contrôle reste rouge, mais sans la ligne « mesure de couverture illisible ».
- **Attendu :** l'erreur nommée, comme les autres cas. Attraper aussi `sqlite3.Error`.

#### n2. `|| true` sur `tests-combine` dans le workflow passe inaperçu
- **Où :** `backend/scripts/tests/test_ci_scripts.sh`, contrôle « couverture : contrôle puis combinaison » ; `.github/workflows/backend.yml`, job `coverage`.
- **Observé :** `run: scripts/ci_checks.sh tests-combine || true` : 104 cas verts, et le job serait vert quoi que dise le contrôle du total.
- **Attendu :** exiger la ligne `run:` exacte pour `tests-shard` et `tests-combine`. Il faut une modification délibérée du workflow, d'où la gravité.

#### n3. Une position Redis oubliée : le jeton de l'administration
- **Où :** `backend/apps/core/tests/log_helpers.py:62-70`.
- **Observé :** la valeur `<identifiant>:<uuid hexadécimal>` liée à `otp:admin:number:` n'est plus retirée (elle l'était à a4c2216). Un code à 6 chiffres peut s'y trouver par hasard (environ 2 chances par million et par passage).
- **Attendu :** ajouter cette position.

### Contrôles non faits
- Suite complète en local sur e0072ba (vue sur la CI).
- Relance réelle, run du lundi, annotation d'un vrai échec sur GitHub.
- `make test` et `make check` en un seul processus ; protection de la branche `main`.

