# Handoff FE-001-a – Base saine du frontend

**Agent :** frontend-react
**Branche :** fix/FE-001-a-base-saine (depuis `main`, commit `53990ed`)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] `.gitignore` : `.vite/` et `.claude/worktrees/`. Les 26 liens de worktrees et les 32 fichiers de `frontend/.vite/` sont retirés de l'index seulement ; ils restent sur le disque. ESLint et Prettier ignorent `.vite`.
- [x] Node 22 déclaré : `.nvmrc` (racine et `frontend/`), `engines: >=22`.
- [x] `ErrorBoundary` (global dans `main.tsx`, et autour des routes) : message en français et « Réessayer » (rechargement), y compris quand une page à la demande ne se télécharge pas (réserve M4).
- [x] M1 : la réponse d'un rafraîchissement parti avant une déconnexion (ou une nouvelle connexion) est ignorée, qu'elle réussisse ou échoue.
- [x] M2 : le délai maximal court jusqu'à la fin de la lecture du corps.

La branche `fix/FE-001-a-integration-correctifs` existait déjà et n'a pas été touchée. Elle n'a aucun commit absent de `main`, mais son worktree (`.claude/worktrees/agent-a16964801fdc40d10`) contient une fusion inachevée (fichiers indexés et conflits) : à examiner par l'utilisateur avant tout nettoyage.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Déconnexion pendant un refresh : session non ressuscitée | API (MSW) | `src/api/client.test.ts` |
| 2 | Réponse tardive (succès ou 401) sans effet sur une nouvelle connexion | API | `client.test.ts` |
| 3 | La nouvelle session ne partage pas le refresh de l'ancienne | API | `client.test.ts` |
| 4 | Corps jamais terminé (200, 400, refresh) : `timeout` ; 204 toujours accepté | API | `client.test.ts` |
| 5 | Erreur de rendu ou page introuvable : message, « Réessayer », oubli au changement de page, axe | composant | `src/components/ui/ErrorBoundary.test.tsx` |
| 6 | Une route qui ne se charge pas ne donne pas un écran blanc | composant | `src/routes/AppRoutes.test.tsx` |
| 7 | Fichier de page bloqué dans un vrai navigateur, puis reprise | e2e (ajouté après le code) | `e2e/page-error.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE)
`npm test` avant le code :
```
 × une page qui ne se charge pas ne laisse pas un écran blanc
 × la réponse tardive ne ressuscite pas la session          expected true to be false
 × une réponse tardive n’écrase pas une nouvelle connexion  expected 'A1' to be 'B0'
 × un refus tardif ne déconnecte pas la nouvelle session    expected null to be 'S0'
 × la nouvelle session ne réutilise pas le rafraîchissement Test timed out in 5000ms
 × corps bloqué (200) / (400) / du rafraîchissement         Test timed out in 5000ms
 FAIL src/components/ui/ErrorBoundary.test.tsx : Failed to resolve import "./ErrorBoundary"
 Test Files  3 failed | 23 passed (26)     Tests  8 failed | 247 passed (255)
```

## 4. Résultat final (VERT), sous Node 21.0.0
```
npm run api:check   : OK (aucun diff après régénération)
npm run lint        : OK
npm run typecheck   : OK
npm run test:cov    : 26 fichiers, 259 tests verts ; 98,06 % lignes, 91,39 % branches
npm run build       : OK ; JS initial 95,28 Ko gzip
npx playwright test : 39 tests verts
npm audit --omit=dev: 1 modérée (i18next < 26.3.4)
```

## 5. Contrat d'API
Aucun changement, aucun nouvel appel.

## 6. Écrans et parcours
Seul ajout visible : l'écran « Impossible d’afficher la page. Vérifiez votre réseau, puis réessayez. » avec « Réessayer ».

## 7. Demandes au backend
Aucune.

## 8. Points d'attention / dette connue
- **Node 22 n'a pas été testé** : la machine n'a que 18.10, 18.18, 20.0 et 21.0 (nvm). Rien n'a été installé. Toutes les commandes ont tourné sous Node 21.0.0 ; `npm` peut donc avertir (`EBADENGINE`). À vérifier sous Node 22 avant le merge. La montée de Vitest/ESLint et l'alerte i18next (réserve M6) restent à traiter.
- **Retrait de l'index** : revenir sur `main` avant le merge remettra ces fichiers sous suivi ; revenir ensuite sur la branche supprimera du disque le cache `frontend/.vite/` (recréé par Vite, sans conséquence).
- `ReadableStream` du corps lu en mémoire avant d'être transmis : adapté aux petits JSON de cette API.
- Non traités ici : M3 (plusieurs onglets), M5/M8 (session en production), mineurs du rapport FE-001.
- Le commit `2081342 « fix »` n'a pas été réécrit (décision laissée à l'utilisateur). Il contient aussi du code backend (journal OTP de développement), hors de cette tâche.

## 9. Commits
- chore: retire du suivi git le cache de Vite et les worktrees des agents
- chore: fixe Node 22 (.nvmrc et engines)
- test(api): déconnexion pendant un rafraîchissement et corps jamais terminé (rouge)
- test(ui): garde d'erreur des pages chargées à la demande (rouge)
- test(api): corrige le typage de la réponse retenue
- fix(api): session non ressuscitée par un refresh tardif, délai appliqué à la lecture du corps
- fix(ui): message et reprise quand une page ne se charge pas (réserve QA M4)
- test(e2e): page impossible à télécharger, reprise par « Réessayer »
- docs(front): handoff FE-001-a
