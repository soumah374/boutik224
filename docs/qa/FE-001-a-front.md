# Rapport QA FE-001-a – front

**Date :** 2026-12-22
**Commit examiné :** 4b54287 (branche `fix/FE-001-a-base-saine`, diff contre `main`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

Limite : Node 22 n'est pas installé sur la machine. Tout a tourné sous Node 21.0.0 ; rien n'a été installé globalement.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat / fix | Ordre respecté |
|--------------|-------------|-------------------|----------------|
| M1 (refresh tardif) et M2 (corps de réponse lent) | 99a6238 | 4eb1acb | oui |
| ErrorBoundary (M4) | 95878fe | 41a6d02 | oui |
| e2e « page impossible à télécharger » | 727e84e | (après coup, sans code produit) | n/a |
| Index nettoyé, Node 22 | – | 7ffd6c4, 6c88a11 (`chore`) | n/a |

48ffb08 ne corrige qu'un type dans le test (une ligne), sans toucher aux assertions.

Preuve d'échec initiale présente et cohérente : oui. Rejouée au commit 95878fe : 3 fichiers en échec, 8 tests en échec, 247 verts, comme dans le handoff.

Mutations manuelles (Stryker non installé), dans un worktree temporaire :
| Mutant | Résultat |
|--------|----------|
| Garde de session sur le succès du refresh retirée | tué |
| Garde de session sur le refus du refresh retirée | tué |
| `inflight` non rattaché au jeton | tué |
| `finally` qui efface n'importe quel `inflight` | SURVIVANT |
| Lecture du corps sans course avec l'abandon | tué |
| Corps non lu dans la tentative | tué |
| Statuts sans corps (204) non traités | tué |
| Garde des routes retirée | tué |
| `resetKey={pathname}` retiré des routes | SURVIVANT |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Install | `npm ci` | OK |
| Tests + couverture | `npm run test:cov` | 26 fichiers, 259 verts ; 98,06 % lignes, 91,4 % branches |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité | `npm audit --audit-level=high` | échoue : 2 critiques, 2 hautes, 8 modérées (déjà connu, FE-001 M6) ; `--omit=dev` : 1 modérée (i18next) |
| Migrations | – | sans objet |
| Contrat OpenAPI | `npm run api:check` | OK, aucun diff |
| Bundle | `npm run build` | JS initial 95,29 Ko gzip (< 200 Ko) ; précache 469,75 Kio |
| Lighthouse | non lancé | – |
| Playwright | `npx playwright test` | 39 verts |
| Index git | `git diff main..HEAD --diff-filter=D` | 26 liens de worktrees et 32 fichiers `frontend/.vite` retirés ; plus aucun suivi ; `.gitignore` à jour |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Fichiers parasites retirés de l'index | contrôle git ci-dessus | oui |
| Node 22 déclaré (`.nvmrc`, `engines`) | lecture des fichiers ; jamais exécuté sous Node 22 | partiel |
| ErrorBoundary, message français, « Réessayer » | `ErrorBoundary.test.tsx`, `AppRoutes.test.tsx`, `e2e/page-error.spec.ts` | oui |
| M1 : refresh tardif ignoré (succès, refus, nouvelle connexion) | `client.test.ts`, 4 cas | oui |
| M2 : délai jusqu'à la fin du corps (200, 400, refresh, 204) | `client.test.ts`, 4 cas | oui |

## 4. Problèmes

### [MAJEUR] Au rechargement, un refresh qui expire est aussitôt rejoué avec le même jeton
- **Où :** `frontend/src/api/client.ts:176-187` (`refreshOnce().catch(() => undefined)` au démarrage, puis second `refreshOnce()` sur le 401).
- **Observé :** session persistée (`R0`), jeton d'accès absent, réponse 200 du refresh dont le corps ne se termine pas : deux appels partent, `["R0","R0"]`, puis erreur `timeout`. Les en-têtes 200 indiquent que le serveur a déjà fait tourner `R0` ; le second appel est une réutilisation, que l'API traite comme un vol (`openapi/schema.yml:313`).
- **Attendu :** un seul envoi d'un même refresh par requête ; si le refresh de démarrage échoue pour cause de réseau ou de délai, remonter l'erreur au lieu d'envoyer la requête sans jeton.
- **Portée :** le `catch` existait déjà sur `main` (erreur réseau, délai avant les en-têtes). Ce lot l'étend au corps lent, qui auparavant restait bloqué. Pas une régression bloquante, à traiter avec M3.
- **Reproduire :** test MSW avec un `tokens` dont seul le refresh est stocké, `timeoutMs: 100`, handler `/auth/refresh/` renvoyant un `ReadableStream` jamais fermé, puis `api.GET('/api/v1/me/')` et comptage des appels.

### [MAJEUR] Node 22 déclaré mais jamais exécuté
- **Où :** `.nvmrc`, `frontend/.nvmrc`, `frontend/package.json:7`.
- **Observé :** aucune vérification sous Node 22, et aucune CI frontend (`.github/workflows/` ne contient que `backend.yml`).
- **Attendu :** `make front-check`, build et Playwright verts sous Node 22 avant la fusion.
- **Reproduire :** `node -v` renvoie `v21.0.0`.

### [MINEUR] Une écriture partie avant une reconnexion est rejouée avec le nouveau jeton
- **Où :** `client.ts:182-188`.
- **Observé :** `PATCH /me/` envoyé avec `A0`, puis déconnexion et nouvelle connexion (`B0`) avant le 401 : la requête est rejouée avec `Bearer B0`. Prouvé par test MSW.
- **Attendu :** ne pas rejouer si la session a changé depuis l'envoi.
- **Portée :** antérieur à ce lot ; demande une déconnexion et un nouvel OTP pendant une requête en vol.

### [MINEUR] Deux comportements sans test
- **Où :** `client.ts:151` (`if (inflight?.done === done)`), `frontend/src/routes/AppRoutes.tsx:20` (`resetKey={pathname}`).
- **Observé :** les deux mutants survivent ; l'oubli d'erreur au changement de page n'est testé que sur le composant isolé.
- **Attendu :** un test d'intégration qui navigue hors d'une page en erreur, et un test d'un troisième appel pendant le refresh de la nouvelle session après la fin de l'ancien.
- **Reproduire :** appliquer le mutant puis `npx vitest run src/api src/routes src/components`.

### [MINEUR] « Réessayer » est le seul bouton de l'écran d'erreur mais a le style secondaire
- **Où :** `frontend/src/components/ui/ErrorBoundary.tsx:23`.
- **Observé :** `type="button"` donne un bouton en contour (visible après FE-005).
- **Attendu :** action principale. À traiter avec les composants (FE-006).

## Vérifié sans défaut
- Déconnexion pendant un refresh : pas de résurrection, pas d'appel à `onSessionExpired`, stockage vide.
- Corps jamais terminé : erreur `timeout` pour 200, 400 et refresh ; 204 accepté.
- 360 px, thèmes clair et sombre, API simulée (`/connexion`, saisie du code, `/profil`, `/vitrine`, `/vitrine/photos`, `/vitrine/modifier`, page d'erreur) : aucune violation axe, aucun débordement horizontal.

## Non vérifié
Node 22, vrai navigateur sur réseau lent, plusieurs onglets (M3, non traité), Lighthouse, Stryker.

## 5. Tâches de suivi proposées
1. (FE) Ne pas rejouer un refresh dont le sort est inconnu ; à regrouper avec M3 (plusieurs onglets).
2. (FE/Ops) Valider sous Node 22 et ajouter une CI frontend ; monter Vitest/ESLint et i18next (FE-001 M6).
3. (FE) Ne pas rejouer une requête d'une session remplacée ; ajouter les deux tests manquants.
