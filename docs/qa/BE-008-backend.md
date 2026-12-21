# Rapport QA BE-008 – backend (Pipeline CI GitHub, partie backend)

**Date :** 2026-12-21 (revue rétroactive, BE-008 déjà dans main)
**Commit examiné :** 1a31384 (commits d'origine : 44c73b7, 3d9ef51, bcbeb8a)
**VERDICT : APPROUVÉ** (sous réserve du réglage GitHub M1, qui revient au propriétaire du dépôt)
BLOQUANT : 0 · MAJEUR : 5 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Test rouge -> pipeline rouge ; schéma périmé -> rouge ; arbre propre -> vert | 44c73b7 (`ci_selftest.sh`) | 3d9ef51 (workflow, `ci_checks.sh`, `check_openapi_schema.sh`) | oui |

Preuve d'échec initiale présente et cohérente : oui (code 127, script absent, 9 assertions en échec ; le garde-fou « 126/127 n'est pas un échec détecté » évite les faux verts). Réserve : 3d9ef51 modifie le motif du cas (b) du self-test (`spectacular --file` devient `spectacular .*--file`) ; signalé dans le handoff, motif toujours strict (voir m3). Le « test » est un script bash, pas du pytest, ce qui est justifié dans le handoff.

## 2. Résultats automatiques (phase 2, pile Docker isolée, une étape à la fois)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Lint / format | `scripts/ci_checks.sh lint` | OK, rc 0 (247 fichiers formatés) |
| Typage | `scripts/ci_checks.sh typecheck` | OK, rc 0 (247 fichiers) |
| Tests + couverture | `scripts/ci_checks.sh tests` | OK, 880 passés, couverture 98,44 % (seuil 90) |
| Sécurité | `scripts/ci_checks.sh bandit` | OK, rc 0, aucune alerte |
| Audit dépendances | `scripts/ci_checks.sh audit` | OK, « No known vulnerabilities found » |
| Migrations | `scripts/ci_checks.sh migrations` | OK, « No changes detected » |
| Contrat OpenAPI | `scripts/ci_checks.sh schema` | OK, « openapi/schema.yml est à jour. » |
| Self-test | `scripts/ci_selftest.sh` | `SELFTEST OK` : (c) 7 étapes vertes, (a) test rouge détecté (code 1), (b) schéma périmé détecté (code 1) |
| Arbre après self-test | `git status --porcelain` | vide : le trap restaure bien test rouge et schema.yml |
| Syntaxe scripts | `bash -n` x3 | OK (shellcheck non installé) |
| Mutation du schéma | couverte par le cas (b) du self-test | pas de mutation supplémentaire |

Pas de code 137 ni de délai dépassé. Note : le chiffre « 206 tests » du handoff est périmé (880 aujourd'hui, le dépôt a évolué depuis).

Preuves sur GitHub (API publique, GET seulement) :
- Run 1 (PR #4, 76837ac) : « Tests et couverture » rouge, `backend-ci-ok` rouge, les 5 autres jobs verts. Run 3 (PR #5, 631be33) : « Schéma OpenAPI à jour » et « Tests et couverture » rouges (le test rouge était déjà dans main), `backend-ci-ok` rouge. Le workflow détecte donc bien les deux défauts et l'agrégateur échoue.
- Runs 2 et 4 (push sur main après fusion) : failure ; run 5 (PR #7, BE-010) : `backend-ci-ok` rouge à cause des démos déjà présentes dans main.
- Après l'annulation (PR #9, c1db2ba) : runs 7 et 8 verts. Dernier run vérifié : run 20 (push main) vert. Les runs récents listés (7 à 20) sont tous en success.
- Retrait des démos : c1db2ba supprime `test_ci_demo_rouge.py` et remet `schema.yml` en 1.0.0 ; `git ls-files | grep -iE "demo|zz_"` est vide ; les branches `ci-demo/*` n'existent plus sur le dépôt distant (seules `main` et `feat/BE-020-...` sont listées).

## 3. Couverture des critères d'acceptation
| Critère | Preuve | OK |
|---------|--------|----|
| Jobs lint, typage, tests + couverture, bandit, pip-audit, migrations, schéma | `backend.yml:40-153` ; exécution réelle de chaque étape ci-dessus | oui |
| Test rouge -> pipeline rouge | self-test (a) ; run GitHub 1 | oui |
| Schéma non régénéré -> pipeline rouge | self-test (b) ; run GitHub 3 | oui |
| Agrégateur échoue si un job échoue, est annulé ou ignoré | `backend.yml:155-172` (`if: always()`, seul `success` accepté) ; runs 1 et 3 | oui (cancelled et skipped lus dans le code, non exécutés) |
| « Une merge request échoue si un des contrôles échoue » | pipeline : oui. Blocage du merge : non en place (voir M1) | partiel |

## 4. Problèmes
### [MAJEUR] M1. Le blocage du merge n'est pas actif (réglage GitHub)
- **Où :** réglages du dépôt (hors code) ; `docs/handoffs/BE-008.md:§6`
- **Observé :** `GET /rules/branches/main` renvoie `[]`, `branches` indique `protected=false` (la route `protection` renvoie 401, non lisible sans authentification). Les PR #4, #5 (démos rouges) et #7 (BE-010, `backend-ci-ok` rouge) ont été fusionnées avec le contrôle en échec. Ces démos prouvent que le workflow détecte les défauts, pas que le merge est bloqué : elles prouvent même le contraire.
- **Attendu :** une règle sur `main` exigeant `backend-ci-ok` (handoff §6).
- **Jugement de gravité :** le code livré remplit le critère côté pipeline (la merge request échoue : runs 1 et 3). L'application du blocage est un réglage que seul le propriétaire du dépôt peut faire, documenté dans le handoff et explicitement laissé décoché par le développeur. Je ne le retiens donc pas comme BLOQUANT du code, mais la définition de « terminé » (« merge uniquement avec verdicts APPROUVÉ ») n'est garantie par rien tant que la règle n'est pas active.
- **Reproduire :** `curl -s https://api.github.com/repos/soumah374/boutik224/rules/branches/main` (réponse `[]`).

### [MAJEUR] M2. Filtre `paths` : le contrôle requis restera « Expected » sur une PR sans changement backend
- **Où :** `.github/workflows/backend.yml:9-13` et `:16-20`
- **Observé :** une PR qui ne touche ni `backend/**` ni `openapi/**` ne lance pas le workflow ; une fois M1 corrigé, `backend-ci-ok` restera en attente et bloquera le merge.
- **Attendu :** CI exécutée sur toute PR vers main. Déjà au suivi : tâche corrective **BE-008-a**.

### [MAJEUR] M3. Dérive entre le Makefile et la CI
- **Où :** `Makefile:62-101` (`check`) vs `backend/scripts/ci_checks.sh`
- **Observé :** `make check` n'exécute ni pip-audit ni le seuil de couverture (`cov` sans `--cov-fail-under`) ; il n'appelle pas `ci_checks.sh`. La « source unique » annoncée est donc dupliquée.
- **Attendu :** `make check` délègue à `scripts/ci_checks.sh all`, ou équivalence testée.

### [MAJEUR] M4. Le self-test n'est lancé nulle part en CI
- **Où :** `.github/workflows/backend.yml` (aucun job), `backend/scripts/ci_selftest.sh`
- **Observé :** la propriété « test rouge -> pipeline rouge » n'est vérifiée en continu par rien ; elle a été démontrée une seule fois à la main (runs 1 et 3, puis annulée).
- **Attendu :** exécution périodique ou à la modification de `.github/**` et `backend/scripts/**`.

### [MAJEUR] M5. Pas d'exécution planifiée de pip-audit
- **Où :** `.github/workflows/backend.yml:6-20` (pas de `schedule`), handoff §8
- **Observé :** une nouvelle vulnérabilité n'est détectée qu'à la prochaine PR touchant le backend.
- **Attendu :** déclencheur `schedule` hebdomadaire.

### [MINEUR] m1. Écart GitLab / GitHub non formalisé
La tâche (`taches-backend.md`) parle de GitLab et de merge request ; l'implémentation est sur GitHub, qui héberge le dépôt, sans décision formelle de l'utilisateur ni mention dans le handoff. Écart de documentation, pas un défaut. `docs/specs/` est absent : prescription d'origine non vérifiable.

### [MINEUR] m2. Cas non couverts par une exécution
`cancelled` et `skipped` de l'agrégateur sont corrects à la lecture (`backend.yml:172`) mais non exercés ; PR dont la base n'est pas main non contrôlées (`backend.yml:8`, ex. PR #8 sans run).

### [MINEUR] m3. Test modifié dans le commit feat
Motif du cas (b) du self-test ajusté dans 3d9ef51 (+1/-1). Divulgué et justifié ; à éviter.

### [MINEUR] m4. Divers
`apt-get install` sans version épinglée (`.github/actions/setup-backend/action.yml:14-15`) ; `pip-audit-ignore.txt` sans garde sur l'échéance de revue ; le chiffre « 206 tests » du handoff est périmé.

Points positifs vérifiés par lecture : `permissions: contents: read`, `persist-credentials: false`, actions épinglées par SHA, entrée de l'agrégateur passée par `env:` (pas d'injection), aucun secret, aucun `pull_request_target`, `ci_checks.sh` sans code de sortie masqué (`|| rc=$?` puis `return "$rc"`), variables d'environnement récentes (clés BLIND_INDEX, OTP, JWT, chiffrement, SMS) fournies par `config/settings/test.py` (`setdefault`) et confirmées par les runs récents verts.

## 5. Tâches de suivi proposées
- Activer la règle de protection de `main` exigeant `backend-ci-ok` puis vérifier `/rules/branches/main` (propriétaire du dépôt) : M1.
- BE-008-a (déjà au suivi) : CI sur toute PR vers main : M2.
- Faire déléguer `make check` à `ci_checks.sh all` : M3.
- Job planifié (self-test et pip-audit hebdomadaires) : M4, M5.
- Documenter formellement le choix GitHub dans la tâche ou l'architecture : m1.

## Non vérifié
- Réglages GitHub de protection (401 sans authentification) ; contenu des logs de runs (seuls les statuts de jobs ont été lus) ; SHA épinglés non revérifiés auprès de GitHub ; `docs/specs/` absent ; cas `cancelled` et `skipped` de l'agrégateur non exécutés ; shellcheck non installé ; le flake `test_request_id` du handoff non observé (880 tests verts, une seule exécution).
