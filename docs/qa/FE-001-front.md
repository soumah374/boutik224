# Rapport QA FE-001 – front

**Date :** 2026-12-22
**Commit examiné :** 4f91142 (branche `feat/FE-001-initialisation-frontend`, diff contre `origin/main`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 8 · MINEUR : 6

Les 8 MAJEUR deviennent des tâches de suivi (section 5). Aucun ne fait échouer un critère d'acceptation de FE-001 ; les M1 à M4 sont des défauts réels, prouvés par un test exploratoire, à corriger avant d'ajouter d'autres écrans.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Erreurs, jetons, refresh unique, 429, délais, retries | fa01590 `test(api)` | 8a905d5 `feat(api)` | oui |
| Connexion OTP, profil, déconnexion, session expirée | f6257f8, 4ad1781, 7f7ef68 `test(auth/profile)` | 2482e26 `feat(auth)` | oui |
| e2e Playwright | d961343 `test(e2e)` | (après coup, sans code produit) | n/a |

Ordre vérifié avec `git log --reverse origin/main..HEAD`. Le commit `chore` ff27add (squelette + client généré) précède les tests, ce qui est normal.

Échec initial rejoué par moi dans des copies jetables (`git archive` + vitest) :
- `fa01590` : 3 fichiers en échec, « Cannot find module './errors' / './tokens' », « no tests » (identique au handoff).
- `f6257f8`, `4ad1781`, `7f7ef68` : `LoginPage.test.tsx` et `ProfilePage.test.tsx` en échec, « Failed to resolve import "../../i18n" » ; les 34 tests de la couche API passent (code déjà livré). Identique au handoff.
- Les commits 5 et 6 (`4ad1781`, `7f7ef68`) ne modifient que `ProfilePage.test.tsx` : `calls <= 3` devient `calls < 2` (le test ne pouvait pas réussir avec `retry:false`), `delay(50)` devient `delay(300)`, et `getByRole` devient `findByRole` (page `lazy`). Ce sont des corrections d'erreurs d'écriture de test, pas un affaiblissement : les assertions sur le comportement sont inchangées. Acceptable.

Mutation manuelle sur `src/api/client.ts` (copie jetable, 8 mutants, `vitest run client.test.ts`) :
| Mutant | Résultat |
|--------|----------|
| refresh non partagé (`inflight =` au lieu de `??=`) | tué |
| retries pour tous les verbes | tué |
| pas de `tokens.clear()` sur refresh 401 | tué |
| second refresh après replay (boucle) | tué |
| 429 ajouté aux statuts relancés | tué |
| suppression de la garde `getAccess() === usedToken` | SURVIVANT |
| refresh déclenché sur tout 401 (sans contrôle du code) | SURVIVANT |

Stryker n'a pas été lancé (non installé) ; mutation manuelle ci-dessus.

Preuve d'échec initiale présente et cohérente : oui.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Install | `npm ci` (Node 21.0.0) | OK, 12 vulnérabilités signalées |
| Tests + couverture | `npm run test:cov` | 5 fichiers, 56 tests verts ; 97,0 % lignes, 92,5 % branches. `tokens.ts` 86 % (l. 23-29), `services.ts` 81 % (l. 55-61) |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Contrat | `npm run api:check` | OK, aucun diff après régénération |
| Build | `npm run build` | OK ; JS initial 90,1 Ko gzip (< 200 Ko) ; LoginPage 39,3 Ko ; ProfilePage 3,8 Ko ; authApi 3 Ko ; CSS 0,35 Ko ; précache PWA 411 Ko |
| Playwright | `npx playwright test` | 1 test vert (chromium, Pixel 5) |
| Sécurité | `npm audit --audit-level=high` | échoue : 2 critiques, 2 hautes (voir M6) ; `--omit=dev` : 1 modérée (i18next) |
| Lighthouse | non lancé | la PWA est créée, mais aucun écran final ; à faire dès FE-002 |

Le handoff est exact sur les chiffres (56 tests, 97 %/92 %, 90 Ko, e2e vert).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Outillage (TS strict, Vite, PWA, ESLint+jsx-a11y, Prettier, Vitest, MSW, axe, Playwright) | `npm run lint/typecheck/test/build`, e2e | oui |
| Client typé généré, `api:check` | `npm run api:check` (vert) ; aucun chemin ni champ inventé : tout passe par `paths`/`components` générés | oui |
| Base URL, Bearer, sans jeton | `client.test.ts` « requêtes de base » | oui |
| ErrorResponse vers ApiError, 429 + Retry-After | `client.test.ts`, `errors.test.ts` | oui |
| Refresh unique partagé (3 requêtes) | `client.test.ts` ; mutant tué | oui |
| Refresh 401 : déconnexion | `client.test.ts` ; mutant tué | oui |
| Pas de boucle, pas de relance du refresh ni des POST | `client.test.ts` ; mutants tués | oui |
| Timeout | `client.test.ts` (en-têtes seulement, voir M2) | partiel |
| Parcours numéro, code, profil, déconnexion | `LoginPage.test.tsx`, `ProfilePage.test.tsx`, `e2e/login.spec.ts` | oui |
| `device_id` UUID v4 stable | `tokens.test.ts`, `LoginPage.test.tsx` | oui |
| Textes en français | `fr.json`, `errors.ts` ; html `lang="fr"` | oui (voir m3) |
| Accessibilité | tests axe sur login et profil (verts) | oui |
| Aucun appel réel | MSW `onUnhandledRequest: 'error'`, `page.route` | oui |

Codes d'erreur gérés (`errors.ts`) : `invalid_otp`, `validation_error`, `account_disabled`, `otp_unavailable`, `invalid_token`, `token_not_valid`, `not_authenticated`, `permission_denied`, `rate_limited`, 5xx, réseau, délai, corps non JSON. Pas de `console.*` dans le code produit ; ni jeton ni numéro dans les logs ou les URL. Le stockage ne contient que `boutik224.refresh` et `boutik224.device_id`. Aucun `.env` commité, `.env.example` fourni et sans secret.

## 4. Problèmes

### [MAJEUR] M1 – Une déconnexion pendant un refresh en vol ressuscite la session
- **Où :** `frontend/src/api/client.ts:100-121` (`refreshOnce`) et `tokens.ts:48-59`.
- **Observé :** si `tokens.clear()` (déconnexion, ou session expirée par un autre chemin) a lieu pendant qu'un refresh est en vol, la réponse du refresh appelle `tokens.set(...)` et remet une session. Test exploratoire (copie jetable, MSW, refresh retardé de 100 ms, `clear()` à 30 ms) : `APRES LOGOUT hasSession= true R1` (échec de `expect(hasSession()).toBe(false)`).
- **Attendu :** un refresh démarré avant le `clear()` ne doit pas écrire ses jetons (compteur de génération de session, ou `AbortController`).
- **Impact :** l'utilisateur croit être déconnecté, mais le refresh token reste en `localStorage`. La déconnexion ne tombe pas en défaut dans l'usage courant, car le POST logout partage le refresh, mais le cas réseau coupé existe.
- **Reproduire :** test exploratoire décrit ci-dessus (supprimé après usage).

### [MAJEUR] M2 – Le délai maximal ne couvre pas la lecture du corps
- **Où :** `client.ts:50-73` (`clearTimeout` dans `finally` dès les en-têtes reçus).
- **Observé :** une réponse dont les en-têtes arrivent puis dont le corps ne se termine jamais (2G, coupure en cours de transfert) n'est jamais interrompue. Test exploratoire avec `timeoutMs: 200` : `corps pendant: HANG>2s`.
- **Attendu :** le délai court jusqu'à la fin de la lecture du corps, ou une erreur `timeout` est levée. C'est le scénario « réseau lent » de la cible : sans cela, l'indicateur de chargement reste indéfiniment (et le bouton « Se connecter » désactivé).

### [MAJEUR] M3 – Plusieurs onglets : rotation du refresh en concurrence
- **Où :** `tokens.ts:39-41` (refresh lu une seule fois au démarrage), `:48-52`.
- **Observé :** l'état de `refresh` est en mémoire dans chaque onglet ; aucun écouteur de l'événement `storage`. L'API fait tourner le refresh et traite une réutilisation comme un vol (révocation de l'appareil, schéma l. 251). Deux onglets ouverts (cas courant d'une PWA) rafraîchissant tour à tour avec un jeton périmé déclenchent donc une déconnexion forcée.
- **Attendu :** relire le refresh depuis le stockage avant chaque refresh, écouter `storage`, ou verrouiller avec `navigator.locks`. Lecture du code ; non reproduit en navigateur multi-onglets.

### [MAJEUR] M4 – Aucun garde d'erreur sur les pages chargées à la demande
- **Où :** `frontend/src/routes/AppRoutes.tsx:5-6,14` ; `grep ErrorBoundary|errorElement src` ne renvoie rien.
- **Observé :** si le chargement d'un chunk échoue (réseau coupé, déploiement qui remplace les fichiers hachés), `React.lazy` rejette et, sans `ErrorBoundary`, React démonte l'application : écran blanc.
- **Attendu :** un `ErrorBoundary` avec message en français et bouton « Réessayer ». C'est précisément le scénario du réseau lent visé par le projet.

### [MAJEUR] M5 – Refresh token en `localStorage` (risque à signaler, comme demandé)
- **Où :** `tokens.ts:5,51`.
- **Observé :** tout XSS peut lire le jeton de longue durée (30 jours). Aucune CSP n'est posée (`index.html`, aucune configuration serveur). Le jeton d'accès, lui, reste en mémoire : bon choix.
- **Recommandation :** (1) court terme : CSP stricte à la livraison (`default-src 'self'`, pas de `unsafe-inline`), pas de HTML injecté (aucun `dangerouslySetInnerHTML` aujourd'hui) ; (2) cible : cookie `HttpOnly; Secure; SameSite=Strict` pour le refresh, posé par le backend, ce qui impose le même site (voir M8) et une protection CSRF sur `/auth/refresh/`. Décision à prendre par l'utilisateur avant la production.

### [MAJEUR] M6 – `npm audit` en échec ; Node non épinglé
- **Où :** `frontend/package.json`, `package-lock.json`.
- **Observé :** `npm audit --audit-level=high` : 12 vulnérabilités (2 critiques, 2 hautes, 8 modérées). Critique : `tinypool <=2.1.1` (pollution de prototype, exécution de code à distance via les options de worker). Haute : `parse5` (jsdom). Modérées : `glob`, `minimatch`, `@vitest/mocker`, `i18next <26.3.4` (déni de service dans `deepExtend`). `i18next` est la seule dépendance de production concernée ; corrigée en 27.x. Les autres sont en développement/test uniquement et non exposées aux utilisateurs. La correction demande Vitest 5, donc Node >= 22.
- **Choix de pins (Vite 6, Vitest 3, ESLint 9 pour Node 21.0.0) :** raisonnable pour débloquer le travail, mais Node 21 est une version non-LTS en fin de vie : le pin fige des vulnérabilités connues. Recommandation : fixer Node 22 LTS (`.nvmrc`, `engines >=22`, CI) puis monter Vitest/ESLint ; aucun `.nvmrc` ni CI frontend n'existe (`make front-check` est manuel).
- **Attendu :** `npm audit --omit=dev --audit-level=high` propre et un audit en CI.

### [MAJEUR] M7 – Écart de contrat : 401 `token_not_valid` et `not_authenticated` non documentés
- **Où :** backend `apps/accounts/authentication.py:33` (`SESSION_INVALID_CODE = "token_not_valid"`) ; `openapi/schema.yml:2658` (`not_authenticated` cité en exemple seulement) ; `/me/` 401 : « Session invalide » sans code.
- **Vérifié :** les codes sont bien émis par le backend (accès expiré, révoqué, compte inactif : `token_not_valid` ; absence d'en-tête : `not_authenticated` par DRF, via `api_exception_handler`) mais le schéma ne les énumère pas. Le client en dépend pour déclencher le refresh (`client.ts:32`). Les tests le couvrent côté front (MSW), mais le contrat ne l'impose pas.
- **Classement :** défaut backend, tâche de suivi (documenter les codes en `enum` ou exemples, ou unifier avec `invalid_token`). Non bloquant pour FE-001 : le front gère les deux codes.

### [MAJEUR] M8 – CORS absent et déploiement non tranché
- **Où :** `grep -rin cors backend/config` : aucune occurrence (pas de `django-cors-headers`).
- **Observé :** le front fonctionne en développement grâce au proxy Vite (`vite.config.ts:30-33`) ; en production, si la PWA et l'API sont sur deux origines, toutes les requêtes seront bloquées par le navigateur.
- **Classement :** décision de déploiement, pas un défaut de FE-001 (le handoff le signale). Recommandation : même origine (reverse proxy), ce qui est aussi requis pour la piste cookie de M5. À trancher avant la mise en production.

### [MINEUR] m1 – Deux mutants survivants dans `client.ts`
- Garde `tokens.getAccess() === usedToken` (l. 152) et contrôle du code avant refresh (l. 150) : aucun test ne les protège. Ajouter (a) deux requêtes parties avec le même jeton périmé dont la seconde reçoit son 401 après le refresh de la première, qui doit se contenter de rejouer ; (b) un 401 avec un autre code sur un endpoint protégé qui ne doit pas déclencher de refresh.

### [MINEUR] m2 – Accessibilité du parcours OTP
- `LoginPage.tsx:98-102` : au passage à l'étape « code », le focus n'est pas déplacé vers le champ code ; un utilisateur de lecteur d'écran n'est pas averti du changement. « Renvoyer le code » (l. 79) n'affiche aucune confirmation en cas de succès. Le message 429 n'a ni compte à rebours ni blocage du bouton (noté dans le handoff). axe est vert, mais il ne détecte pas ces points.

### [MINEUR] m3 – Textes en français hors de `fr.json`
- `src/api/errors.ts:82-107` (messages d'erreur) et `AppRoutes.tsx:9` (`aria-label="Chargement"`) sont codés en dur. Tous en français, donc conformes pour l'instant, mais non centralisés pour l'i18n.

### [MINEUR] m4 – PWA non installable
- `vite.config.ts:21` : `icons: []`. Sans icônes 192/512, le navigateur ne propose pas l'installation ; Lighthouse PWA échouera. À traiter avant la première livraison.

### [MINEUR] m5 – Exemple `PaginatedDeviceList` erroné (backend)
- `openapi/schema.yml:37-60` : `results` imbriqué (objet `{next, previous, results}` dans `results`), URL `next` pointant vers `api.example.org/accounts/` avec un `"` parasite. Confirmé. Sans effet sur FE-001 (endpoint non utilisé) ; à corriger côté backend avant que FE-002 ou un autre ne s'en serve pour un handler MSW.

### [MINEUR] m6 – Détails
- `vite.config.ts:32` : `env.VITE_DEV_API_TARGET ?? ...` ne tient pas compte d'une variable définie mais vide (proxy cassé). `Retry-After` n'est pas respecté pour les 502/503/504 relancés (attente fixe 500 ms / 1 s). Couverture de `tokens.ts` 86 % (chemin « stockage indisponible » l. 23-29).

## 5. Tâches de suivi proposées
1. (FE) M1 : génération de session pour ignorer un refresh périmé + test rouge d'abord.
2. (FE) M2 : appliquer le délai au corps de réponse (lire le corps dans la tentative ou garder l'`AbortController` actif) + test.
3. (FE) M3 : verrou multi-onglets (`navigator.locks`) ou relecture/écoute `storage` + test.
4. (FE) M4 : `ErrorBoundary` global et par route, message français, « Réessayer ».
5. (FE/Ops) M6 : Node 22 LTS (`.nvmrc`, `engines`), montée de Vitest/ESLint, `npm audit --omit=dev` en CI.
6. (Décision) M5/M8 : stratégie de session en production (CSP + même origine, puis cookie HttpOnly), à décider avec l'utilisateur.
7. (BE) M7 et m5 : documenter `token_not_valid`/`not_authenticated` dans le schéma et corriger l'exemple `PaginatedDeviceList`.
8. (FE) m1 à m4, m6 : tests des mutants survivants, focus et confirmation de renvoi, i18n centralisée, icônes PWA, audit Lighthouse mobile dès le premier écran réel.
