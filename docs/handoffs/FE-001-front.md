# Handoff FE-001 – Initialisation du frontend, couche API et connexion OTP

**Agent :** frontend-react
**Branche :** feat/FE-001-initialisation-frontend
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] `frontend/` : React 18, TypeScript strict, Vite, PWA (vite-plugin-pwa), ESLint (+ jsx-a11y), Prettier, Vitest + Testing Library + MSW + vitest-axe, Playwright. Scripts : `npm test`, `api:generate`, `api:check`, `lint`, `typecheck`, `build`, `test:cov`, `e2e`.
- [x] Client typé généré depuis `../openapi/schema.yml` (`src/api/generated/schema.d.ts`, commité ; `npm run api:check` échoue s'il est périmé).
- [x] Client HTTP : base URL par `VITE_API_BASE_URL`, jeton Bearer, rafraîchissement unique partagé, déconnexion si le refresh répond 401, `ErrorResponse` converti en `ApiError`, 429 + `Retry-After`, délai maximal (20 s), nouvelles tentatives limitées aux GET/HEAD (502/503/504, coupure, délai), jamais pour le refresh.
- [x] Parcours : numéro → code SMS → profil (`GET /me/`) → déconnexion. `device_id` UUID v4 généré une fois et conservé.
- [x] Textes en français (i18next, `src/i18n/fr.json`) ; messages d'erreur dans `src/api/errors.ts`.
- [x] Aucun appel réel : MSW (tests de composants et de l'API), `page.route` (Playwright).

## 2. Choix d'outil : openapi-typescript + openapi-fetch (plutôt qu'Orval)
- Génère seulement des types (`.d.ts`, aucun code généré) ; le runtime est `openapi-fetch` (~6 Ko), qui s'intègre bien au bundle < 200 Ko.
- Un `fetch` personnalisé est un point d'extension propre : c'est là que vivent jeton, rafraîchissement, délais et erreurs. Orval imposerait un mutateur personnalisé et générerait du code (et des hooks TanStack Query) à relire.
- Sortie déterministe : `npm run api:check` (régénère puis `git diff --exit-code`) détecte un schéma modifié sans régénération.

## 3. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Base URL, Bearer, pas d'en-tête sans jeton | API (MSW) | `src/api/client.test.ts` |
| 2 | 400 → `ApiError` avec `details` ; 429 → `retryAfter`, aucune relance | API | `client.test.ts`, `errors.test.ts` |
| 3 | 401 `invalid_otp` ne déclenche pas de refresh | API | `client.test.ts` |
| 4 | 401 `token_not_valid` → refresh → rotation enregistrée → requête rejouée (GET et PATCH avec corps) | API | `client.test.ts` |
| 5 | 3 requêtes concurrentes → 1 seul refresh | API | `client.test.ts` |
| 6 | Refresh persisté sans accès (rechargement) → refresh avant la requête | API | `client.test.ts` |
| 7 | Refresh 401 `invalid_token` → session effacée + `onSessionExpired` | API | `client.test.ts` |
| 8 | Refresh : jamais relancé (503, délai dépassé), session conservée | API | `client.test.ts` |
| 9 | Pas de boucle de refresh (second 401 remonté) | API | `client.test.ts` |
| 10 | GET relancé (503, coupure) avec attente croissante, borné ; POST jamais relancé ; 4xx jamais relancé | API | `client.test.ts` |
| 11 | Coupure → `network_error`, lenteur → `timeout` | API | `client.test.ts` |
| 12 | Jetons : accès en mémoire seulement, refresh persisté, stockage indisponible, `device_id` UUID v4 stable | unitaire | `tokens.test.ts` |
| 13 | Messages français, durée d'attente 429, corps non JSON (502) | unitaire | `errors.test.ts` |
| 14 | Connexion : numéro vide, 400 (message du champ), 429, réseau absent, envoi lent (bouton bloqué, un seul appel), axe | composant | `src/features/auth/LoginPage.test.tsx` |
| 15 | Code : 6 chiffres, `device_id` conservé entre deux essais, `invalid_otp`, 403 `account_disabled`, renvoi / changement de numéro, succès → profil, contenu du stockage | composant | `LoginPage.test.tsx` |
| 16 | Profil : redirection sans session, squelette, nom vide, 500 + « Réessayer », refresh transparent, session refusée → message sur la page de connexion, déconnexion (204, 401, réseau absent), axe | composant | `src/features/profile/ProfilePage.test.tsx` |
| 17 | Parcours complet sur navigateur (Pixel 5) | e2e | `e2e/login.spec.ts` |

## 4. Preuve de l'échec initial (ROUGE)
Commit `fa01590` (api), avant implémentation :
```
 FAIL  src/api/client.test.ts [ src/api/client.test.ts ]
 FAIL  src/api/errors.test.ts [ src/api/errors.test.ts ]
 FAIL  src/api/tokens.test.ts [ src/api/tokens.test.ts ]
 Test Files  3 failed (3)      Tests  no tests
 (Cannot find module './errors' / './tokens' / './client')
```
Commits `f6257f8` / `4ad1781` (écrans), avant implémentation :
```
 FAIL  src/features/profile/ProfilePage.test.tsx
 Error: Failed to resolve import "../../i18n" ... Does the file exist?
 FAIL  src/features/auth/LoginPage.test.tsx
 Test Files  2 failed (2)
```
Le commit `4ad1781` corrige une erreur d'écriture de test (relance du 500) et `7f7ef68` ajuste l'attente du squelette (page `lazy`) ; tous deux avant le code.

## 5. Résultat final (VERT)
```
npm test        : 5 fichiers, 56 tests verts
npm run test:cov: 97 % lignes, 92 % branches (seuil 80 % configuré)
npm run lint    : OK (ESLint + Prettier)
npm run typecheck : OK
npm run build   : OK — JS initial 90 Ko gzip ; LoginPage 39 Ko gzip (zod + react-hook-form) ; ProfilePage 4 Ko
npm run api:check : OK (schéma = types commités)
npx playwright test : 1 test vert (chromium, Pixel 5)
```
`make front-check` enchaîne api:check, lint, typecheck et couverture. Il n'est pas dans `make check` (qui s'exécute dans le conteneur backend) : à ajouter à la CI quand elle existera.

## 6. Écrans et parcours (frontend)
- `/connexion` : numéro (`type=tel`) → « Recevoir le code » → code (`autocomplete=one-time-code`, 6 chiffres) → « Se connecter ». Boutons « Renvoyer le code » et « Changer de numéro ». Bandeau « Votre session a expiré » si le serveur a refusé la session.
- `/profil` (protégé) : nom (ou « Nom non renseigné »), numéro masqué, profil, « Se déconnecter ». Squelette de chargement ; erreur avec « Réessayer ».
- `is_new_user` n'est pas encore exploité (pas d'onboarding dans FE-001) : on va au profil.
- Stockage navigateur : uniquement `boutik224.refresh` (jeton) et `boutik224.device_id` (UUID). L'accès reste en mémoire ; aucun numéro ni nom stocké.

## 7. Écarts et questions sur le contrat d'API (rien n'a été modifié)
1. **Code du 401 d'accès expiré.** La consigne parlait de « 401 `invalid_token` » ; en réalité, sur les endpoints protégés, un accès expiré, forgé ou révoqué répond `token_not_valid` (`authentication.py`, `SESSION_INVALID_CODE`), et seul `/auth/refresh/` répond `invalid_token`. Le schéma ne documente pas `token_not_valid` ni `not_authenticated` (accès absent). Le client déclenche le refresh sur ces deux codes et déconnecte quand le refresh répond 401. **Demande au backend :** documenter ces codes dans le schéma (ou les unifier avec `invalid_token`).
2. **Exemple `PaginatedDeviceList` de `/auth/devices/`** : `results` est imbriqué deux fois (un objet `{next, previous, results}` dans `results`). Les URL `next`/`previous` pointent vers `http://api.example.org/accounts/` avec un `"` parasite. Non utilisé en FE-001, mais l'exemple ne doit pas servir de base à un handler MSW.
3. **CORS** : aucune configuration CORS dans `backend/config`. En dev, Vite proxifie `/api` (`VITE_DEV_API_TARGET`, défaut `http://localhost:8000`) ; en production, il faut servir le front et l'API sur la même origine ou ajouter CORS côté backend. À trancher avant le déploiement.
4. Le refresh n'est jamais rejoué (réponse perdue → on conserve la session mais le prochain refresh sera peut-être une « réutilisation » et révoquera l'appareil). Comportement conforme à la description de `/auth/refresh/` ; à garder en tête côté UX réseau lent.
5. Schéma : le schéma `_Ref` a un nom préfixé par `_` (générateur) ; sans conséquence pour le client.

## 8. Points d'attention / dette connue
- **Node** : la machine de développement a Node 21.0.0. J'ai donc épinglé Vite 6, Vitest 3, ESLint 9, TypeScript 5.9, i18next 25 (compatibles Node >= 20.9) au lieu des dernières majeures qui exigent Node >= 22. `engines` : `>=20`. À réévaluer quand l'équipe fixera la version de Node (ajouter un `.nvmrc`/CI).
- **Contournement `fetch(url, init)`** : sous Node 21.0 (undici), `fetch(Request)` perd les en-têtes avec MSW ; le client appelle donc `fetch(url, init)` et copie le corps en mémoire (petits JSON). Les envois de fichiers iront directement vers S3 par URL présignée, hors de ce client.
- **Refresh en `localStorage`** : exposé à un XSS (CSP stricte à prévoir en production). Alternative à discuter : cookie `HttpOnly` côté backend. À valider par l'utilisateur.
- Quota 429 : le message indique l'attente mais il n'y a pas de compte à rebours ni de blocage du bouton.
- PWA : manifeste sans icônes, service worker minimal (pré-cache de l'application, aucune réponse d'API en cache). Le cache hors ligne des vitrines/carte de fidélité viendra avec ces écrans.
- Prochaines intégrations possibles du contrat : référentiels (`/ref/*` avec ETag), vitrines, média (`/media/upload-url/` → PUT S3 présigné → `/complete/` → polling).
- Le `device_name` (facultatif) n'est pas envoyé (éviter l'empreinte navigateur).

## 9. Commits
- chore(frontend): squelette Vite, React 18, TypeScript strict, Vitest, ESLint, PWA et client OpenAPI généré
- test(api): erreurs, jetons, rafraîchissement unique, 429, délais et nouvelles tentatives (rouge)
- feat(api): client typé, erreurs communes, jetons, rafraîchissement unique, délais et nouvelles tentatives
- test(auth): parcours de connexion OTP et affichage du profil, déconnexion, session expirée (rouge)
- test(profile): le profil redevient disponible au deuxième essai (rouge)
- test(profile): attend le squelette de la page chargée à la demande
- feat(auth): connexion par code SMS, profil et déconnexion, textes en français
- test(e2e): parcours Playwright connexion OTP, profil, déconnexion; cible make front-check
- docs(front): handoff FE-001
