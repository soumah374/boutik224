# Rapport QA BE-008-a – backend

**Date :** 2026-12-21
**Commit examiné :** 272d352 (branche fix/BE-008-a-ci-toutes-pr, base origin/main b4865db)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Détection des changements, agrégateur | f2bee4d | 6043fbb | oui |
| pip-audit explicite hors ligne | 57fa5dc | 6043fbb | oui |
| make check délègue à ci_checks.sh | (couvert par 6043fbb) | 23aafb5 (refactor) | oui |

Preuve d'échec initiale présente et cohérente : oui (24/43 puis 2/45 en échec dans le handoff).

Mutations manuelles (copies des scripts hors dépôt, 14 mutants) : 13 tués. Survivant : retrait de `pipefail` dans `ci_changes.sh` (voir m2).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests des scripts CI, bash 3.2.57 (macOS) | `/bin/bash backend/scripts/tests/test_ci_scripts.sh` | CI SCRIPTS OK (45 cas) |
| Idem, bash 5.3.3 | idem | OK (45 cas) |
| Idem, `env -i` (sans HOME ni config git) | idem | OK ; `git status` du worktree inchangé |
| `make check` complet (db, redis, api) | `mk.sh check` | code 0, 1 min 45 : ruff « All checks passed », « 247 files already formatted » (le format-check est bien couvert par lint), mypy « no issues found in 247 source files », bandit sans sortie, pip-audit « No known vulnerabilities found », migrations OK, schéma OK, 880 passed, CI SCRIPTS OK |
| actionlint | `rhysd/actionlint:1.7.12` sur le dépôt, sans réseau | aucune sortie, aucune erreur |
| Syntaxe | `bash -n` sur tous les .sh | OK ; modes 100755 pour tous les scripts |
| Audit hors ligne | `ci_checks.sh audit` avec `PIP_AUDIT_PROBE_URL` injoignable (dans le conteneur) | code 1, « audit NON effectué » |
| Conflit avec fix/BE-005-a-bus-evenements | `git merge-tree --write-tree HEAD fix/BE-005-a-bus-evenements` | fusion propre (arbre 388b60a), aucun conflit |
| Contrat OpenAPI | `make schema` dans make check | schéma régénéré, pas de changement |

## 3. Couverture des critères d'acceptation
| Critère | Test / vérification | OK |
|---------|---------------------|----|
| backend-ci-ok répond sur toute PR vers main | workflow : `pull_request` sans `paths` (relu) ; non exécutable ici | oui (relu) |
| Jobs lourds seulement si nécessaire | détection : cas docs/frontend/autre workflow, renommages, suppressions, nom accentué, base avancée | oui |
| Sauté volontairement vs sauté/annulé/échoué ; rouge si détection en échec | agrégateur : 14 cas dont détection failure/cancelled/skipped/vide, flag vide, résultat inconnu | oui |
| Auto-test en CI quand utile et chaque semaine | `selftest=true` sur scripts/ci/workflow/action ; `schedule` lundi 05:17 UTC | oui (relu) |
| pip-audit hebdomadaire, dans make check, jamais de faux succès hors ligne | job `audit`, cible `audit`, test de la sonde réseau | oui |
| Pas de duplication de commandes | make lint, typecheck, security, audit, migrations-check passent par ci_checks.sh | oui, sauf `test` et `schema` (voir m4) |

Faux verts examinés sans défaut trouvé : fichiers sous `backend/**` (pyproject, uv.lock, compose, .python-version, scripts), `openapi/**`, workflow et action composite déclenchent tous les jobs. Le Makefile racine n'est pas utilisé par la CI (choix documenté). Détection vide, partielle ou en erreur : le script n'écrit rien sur stdout en cas d'erreur, et une sortie vide donne un flag vide que l'agrégateur refuse. Noms hostiles : `-z` puis conversion en lignes ; un nom contenant un saut de ligne ne peut que produire un faux positif, jamais masquer un chemin. Sécurité : `permissions: contents: read`, actions épinglées par SHA, aucune expression dans un `run` (SHA et événement passés par `env:`), pas de `pull_request_target`.

## 4. Problèmes
### [MAJEUR] M1. Rien n'empêche un job ajouté plus tard d'échapper à l'agrégateur
- **Où :** .github/workflows/backend.yml:252 (`needs`) et :278-287 (arguments), backend/scripts/tests/test_ci_scripts.sh (aucun test du workflow)
- **Observé :** la liste `needs` et les arguments de l'agrégateur sont écrits à la main. Un nouveau job oublié dans les deux listes est ignoré, et `backend-ci-ok` reste vert s'il échoue. Les tests ne couvrent que les scripts, pas le câblage du workflow. Le câblage actuel est correct (relu ligne par ligne).
- **Attendu :** un test (ou une étape du job ci-scripts) qui compare les jobs du workflow, hors `backend-ci-ok`, avec `needs` et les arguments passés.
- **Reproduire :** ajouter un job `foo` en échec sans toucher `needs` : `backend-ci-ok` ne le voit pas.

### [MINEUR] m1. Une PR peut modifier les scripts de détection et d'agrégation, non documenté
- **Où :** docs/handoffs/BE-008-a.md (absent) ; checkout du commit de fusion sur `pull_request`
- **Observé :** une PR qui change `ci_changes.sh` ou `ci_aggregate.sh` (ou le workflow) exécute sa propre version : elle peut tout rendre vert. C'est inhérent à `pull_request` (le workflow lui-même est modifiable) donc acceptable, mais aucune mention.
- **Attendu :** le documenter et proposer une revue obligatoire (CODEOWNERS sur `.github/` et `backend/scripts/`) avec la protection de main.

### [MINEUR] m2. La détection dépend de `pipefail` côté GitHub
- **Où :** .github/workflows/backend.yml:62 (`... | tee -a "$GITHUB_OUTPUT"`) ; mutant survivant (backend/scripts/ci_changes.sh:10)
- **Observé :** le job `detect` redéfinit `defaults.run` ; si le `shell: bash` du niveau workflow n'est pas hérité, le pipe masque l'échec du script. Le résultat reste rouge (sorties vides refusées par l'agrégateur), mais pour une raison indirecte. Le test ne tue pas la mutation « sans pipefail ».
- **Attendu :** écrire la sortie dans une variable ou un fichier puis la publier, ou déclarer `shell: bash` dans ce job.

### [MINEUR] m3. Message hors ligne sans issue pour lancer le reste
- **Où :** backend/scripts/ci_checks.sh:48-49 ; Makefile (`check`)
- **Observé :** hors ligne, `make check` s'arrête à `audit` (4e étape) avant migrations, schéma et tests, et le message ne dit pas comment continuer. La sonde échoue en moins de 1 s si le réseau est coupé ; sur réseau lent, attente maximale de 10 s (`PIP_AUDIT_PROBE_TIMEOUT`), jamais de faux succès.
- **Attendu :** mentionner `make -k check` ou les cibles individuelles ; documenter dans CLAUDE.md que `make check` exige le réseau et git.

### [MINEUR] m4. Premières PR à observer : liste du handoff insuffisante pour activer la protection
- **Où :** docs/handoffs/BE-008-a.md §7
- **Observé :** manquent : une PR volontairement cassée sur les scripts de détection (doit être rouge), une branche en retard sur main, une PR annulée par la concurrence (le contrôle doit rester non vert), une PR en conflit de fusion (le workflow ne démarre pas, le contrôle reste « Expected »), et la vérification que `detect` échoue bien (rouge) si un SHA est introuvable. `test` et `schema` du Makefile restent distincts de la CI (couverture, régénération au lieu de comparaison) : hors périmètre (BE-002-a).
- **Attendu :** compléter la liste avant d'activer la protection.

## 5. Tâches de suivi proposées
- M1 : test de cohérence workflow / agrégateur.
- m1 et m4 : CODEOWNERS, documentation et liste d'observation complétée.
- m2 : rendre la publication des sorties indépendante de `pipefail`, ajouter le test correspondant.
- m3 : message et documentation de `make check` hors ligne.

## 6. Non vérifié
Exécution réelle sur GitHub (SHA de base et de tête sur `pull_request`, commit de fusion extrait, `fetch-depth: 0`, héritage du shell dans `detect`, cron, auto-test en CI, résultat des jobs sautés vu par un contrôle requis). Validité des SHA épinglés des actions (non recontrôlés, inchangés). Détection réelle d'une vulnérabilité par pip-audit (seul le cas « aucune » observé). Mutations du workflow non faisables localement.
