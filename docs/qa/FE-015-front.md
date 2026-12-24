# Rapport QA FE-015 – front

**Date :** 2026-12-24
**Commit examiné :** f778788b5c58dadec74225ad61dd688099ee4b53 (`fix/FE-015-accueil-page-quittee`, depuis `origin/main` ae1a72a)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 5

Le MAJEUR est une régression de cette branche, étroite et sans perte de session : à corriger de préférence avant la fusion. Je ne la classe pas BLOQUANT parce qu'elle demande deux navigations pendant une réponse en attente et qu'un appui sur la navigation suffit à en sortir.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Aucune réponse tardive ne ramène en arrière | 0135955 | e788ef3 | oui |
| Sept envois au plus, deux conditions de `client.ts` | c74850c, 11a3008, 480d3fb | 9f364e0 | oui |
| Redirections `<Navigate>` tardives | dda4172 | c1918cf | oui |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur des extractions `git archive`.

| Commit | Résultat rejoué |
|---|---|
| 0135955 | 7 échecs sur 67 ; `home-leave.spec.ts` en échec (la page des cartes n'apparaît pas) |
| c74850c | 1 échec (8 envois au lieu de 7) |
| 11a3008 | 2 échecs, dont le test de l'envoi de 34 s (mauvais horaire) |
| 9f364e0 | 1 échec : le même test |
| dda4172 | 2 échecs sur 2 |
| 480d3fb | 66 verts |

Aucun test existant affaibli, aucun `skip`.

## 2. Résultats automatiques
Node 21.0.0 (le projet demande 22 ou plus). Charge de la machine : 16 à 40.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 61 fichiers, 1183 verts ; lignes 99,10 %, branches 94,48 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité | `npm audit --audit-level=high` | **code 1** (MINEUR 5) ; `--omit=dev` : code 0 |
| Contrat | `npm run api:check` | OK, aucun écart |
| Build / bundle | `npm run build` | `index` 111,84 Ko + `schemas` 40,33 Ko gzip (< 200 Ko) |
| Playwright | `CI=1 npx playwright test --workers=1` | 169 passed ; 4173/4174 libres avant et après |
| Fusion | `git merge-tree --write-tree origin/main HEAD` (c9f8021) | code 0, aucun conflit, aucun fichier commun. Les tests n'ont pas été lancés sur le résultat fusionné |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Position tardive : l'adresse ne change pas, premier chargement compris | `HomeLeave.test.tsx`, `home-leave.spec.ts` | oui |
| Sept envois au plus, minuterie en avance | `resume.test.ts` | oui |
| Deux conditions de `client.ts` | `resume.test.ts` | oui, mutations détectées |
| Attente après `Retry-After` décrite justement | handoff FE-014 §6 | oui pour le cas d'une reprise ; voir MINEUR 1 |

### Cause et correctif
Cause confirmée : la page suivante est paresseuse et la précédente reste montée pendant son chargement. Le correctif ferme aussi l'intervalle décrit par la QA FE-014 : avec la réponse donnée par un `MutationObserver` à l'apparition de « Mes cartes », le test de `HomePage` échoue 3 fois sur 3 sur ae1a72a et passe 3 fois sur 3 sur f778788.

`HomePage.test.tsx` + `HomeLeave.test.tsx` répétés 20 fois sous charge 22 : 20 fois 57 verts.

### Position : cas essayés
| Cas | Résultat |
|---|---|
| Resté sur l'accueil, StrictMode | quartier appliqué |
| Même adresse, autres paramètres | appliqué, paramètres gardés |
| Changement d'ancre | appliqué |
| Parti puis retour arrière avant l'arrivée du code | appliqué (la personne est sur l'accueil) |
| Double navigation (deux pages en chargement) | adresse de la dernière conservée |
| `MemoryRouter` (tests) et `BrowserRouter` (Chromium) | conformes |

### Redirections légitimes
Création, modification, connexion avec retour à la page demandée, « Vitrines » et position : couvertes par la suite (verte). Connexion quittée pendant que la page suivante se charge : la session s'ouvre et la personne arrive sur la page demandée (sur ae1a72a, elle était détournée vers `/profil`). Exception : MAJEUR 1.

### `UNSAFE_NavigationContext`
Risque **acceptable avec réserves** (MINEUR 2). Moyens publics écartés : `useLocation` rend l'adresse affichée, donc périmée pendant la transition ; `useNavigation` exige un routeur à données, absent. `window.location.pathname` est public et suffirait avec le `BrowserRouter` actuel sans `basename`, mais pas avec le `MemoryRouter` des tests, qu'il faudrait changer.

### Envois
`MAX_SENDS = 7`, fenêtre de 35 s inchangée.

### Mutations
Sur une copie, restaurées après chacune. 15 essayées, 13 détectées, 2 survivantes.

| Mutation | Résultat |
|---|---|
| `client.ts:204` sans `sent.notBefore < windowMs` | détectée (2 échecs) |
| `client.ts:273` sortie sans envoi retirée | détectée (9 échecs) |
| `MAX_SENDS` retiré, 6, 8 | détectées |
| `useStillHere` sans l'adresse, sans le montage | détectées (4 et 1 échecs) |
| Chacune des gardes (connexion, création ×2, modification, vitrines), `setState` idle | détectées |
| `useStillHere.ts` : `mounted.current = true` retiré | **survit** (MINEUR 2) |
| `authApi.ts` : `stillHere()` évalué après `tokens.set` | **survit** ; probablement équivalente |

## 4. Problèmes

### [MAJEUR] 1. Connexion : quittée puis retrouvée avant la réponse, la personne reste sur le formulaire alors qu'elle est connectée
- **Où :** `frontend/src/features/auth/authApi.ts:50` et `:53` ; `frontend/src/lib/useStillHere.ts:25`.
- **Observé :** code envoyé, puis « Mes cartes », puis retour arrière avant la réponse. La session s'ouvre, l'adresse reste `/connexion` et l'étape « Numéro de téléphone » s'affiche, vide, sans message. La personne peut croire à un échec et demander un nouveau SMS. L'instance qui a envoyé le code est démontée, et la nouvelle ne redirige pas une session déjà ouverte.
- **Attendu :** la personne est sur la page de connexion : elle doit aller à la destination, comme sur ae1a72a (`/profil`).
- **Reproduire :** dans Chromium, sur `vite preview`, avec la réponse de `POST auth/verify/` retenue : `/connexion`, « Recevoir le code », « Se connecter », lien « Mes cartes », `page.goBack()`, libérer la réponse. f778788 : `/connexion`, session enregistrée, formulaire visible. ae1a72a : `/profil`. Même résultat en Vitest avec `navigate(-1)`.
- **Piste :** pour la connexion, décider sur la seule adresse courante de l'historique, sans exiger que l'instance d'origine soit montée ; ajouter ce test.

### [MINEUR] 1. Le texte du §6 reste trop large
- **Où :** `docs/handoffs/FE-014-front.md:165` ; `frontend/src/api/client.ts:311-315`.
- **Observé :** « Après un 429 avec `Retry-After`, il patiente » n'est vrai que si un envoi a précédé. Au premier envoi, le jeton est tenu pour intact : aucune attente n'est notée. À l'inverse, tout statut portant `Retry-After` (503 compris) fait attendre pendant une reprise. Lu dans le code, pas rejoué.
- **Attendu :** « Pendant une reprise, après une réponse avec `Retry-After`… ». La précision figure dans le handoff FE-015, pas dans celui-ci. Le reste (moins de 35 s, verrou, abandon à 20 s) concorde avec le code.

### [MINEUR] 2. Dépendance à une API interne peu gardée
- **Où :** `frontend/src/lib/useStillHere.ts:13-14` et `:19` ; `frontend/package.json` (`react-router-dom: ^7.18.8`).
- **Observé :** la version n'est figée que par `package-lock.json`. La conversion `as unknown as` empêche le typage de signaler un changement. Passer à `createBrowserRouter` donnerait un `navigator` sans `location` : les tests Vitest, en `MemoryRouter`, resteraient verts et seuls les parcours Playwright le verraient (déduit). Aucun test en `StrictMode` : sans la ligne 19, aucune redirection ne partirait en développement.
- **Attendu :** un test en `StrictMode`, et soit la version épinglée (`~`), soit un commentaire près de `main.tsx`.

### [MINEUR] 3. La redirection de fin de session l'emporte bien sur la page demandée (antérieur)
- **Où :** `frontend/src/features/auth/RequireAuth.tsx:13`.
- **Observé :** reproduit (le handoff disait « déduit »). Sur `/profil`, `GET me/` retenu ; demande de `/shops/7`, code pas encore arrivé ; réponse 401 puis refresh refusé : la personne est sur `/connexion`, et y reste après l'arrivée du code. Identique sur ae1a72a.
- **Attendu :** la page publique demandée s'affiche. Hors critères de FE-015.

### [MINEUR] 4. Deux commits laissent un test en échec
- **Où :** 11a3008 et 9f364e0 (`frontend/src/api/resume.test.ts`), corrigé par 480d3fb.
- **Observé :** le second est un commit `fix` rouge, ce qui gêne `git bisect`. Déclaré au handoff pour 11a3008 seulement.

### [MINEUR] 5. `npm audit --audit-level=high` échoue (hors branche)
- **Où :** `frontend/package-lock.json`, non modifié par la branche.
- **Observé :** 12 vulnérabilités, dont `tinypool` (critique) et `parse5` (haute), dans les dépendances de développement. En production : une modérée (`i18next`).
- **Attendu :** une tâche de mise à jour.

## 5. Tâches de suivi proposées
- MAJEUR 1, de préférence avant la fusion.
- MINEUR 1 et 2.
- `RequireAuth` pendant une transition (MINEUR 3).
- Mise à jour des dépendances (MINEUR 5).

## Non vérifié
Node 22 et la CI ; Firefox, Safari, appareils réels ; vrai backend ; `stryker` (mutations manuelles) ; Lighthouse ; suite complète sur la fusion avec c9f8021 ; les « 15 exécutions en échec » annoncées au handoff ; retour sur la modification de vitrine avant la réponse ; agents de relecture spécialisés non lancés.

---

## Contre-revue – corrections

**Date :** 2026-12-24
**Commit examiné :** 71c44e8579127b34bd47f5842b8ed0c9827cb904 (`git diff f778788..71c44e8`, `origin/main` c9f8021 fusionnée par d5503e8)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 9 (6 nouveaux, 3 reportés)

### Sort des constats
| Constat | État | Vérification |
|---|---|---|
| Majeur 1, connecté devant le formulaire | corrigé | rejoué dans Chromium, réponse avant et après le retour : `/profil` |
| Mineur 1, texte `Retry-After` | corrigé | conforme au code |
| Mineur 2, API interne | corrigé | garde-fous détectés par mutation |
| Mineur 3, `RequireAuth` | reporté (antérieur, documenté) | |
| Mineur 4, commits rouges | reporté (documenté) | |
| Mineur 5, `npm audit` | reporté (hors branche, lock inchangé) | |

TDD : `15bbb4a` précède `0fad82b`. Rejoué : 7 échecs sur 88 et `useStillOnPage.test.tsx` qui ne se charge pas, comme annoncé.

### Contrôles (Node 21.0.0)
| Vérification | Résultat |
|---|---|
| `test:cov` | 62 fichiers, 1195 verts ; lignes 99,05 %, branches 92,60 % (voir MINEUR 6) |
| `lint`, `typecheck`, `api:check` | OK |
| `build` | `index` 111,84 Ko + `schemas` 40,33 Ko gzip |
| `CI=1 npx playwright test --workers=1` | 170 passed ; 4173/4174 libres avant et après |

### Parcours dans Chromium (version construite, API simulée)
| Cas | Résultat |
|---|---|
| Connexion : parti, revenu avant ou après la réponse | `/profil`, pas de formulaire |
| Modification et création : parti, revenu, réponse | `/vitrine` |
| Session rétablie au rechargement sur `/connexion` | destination demandée (`/vitrine`) |
| Session ouverte par un autre onglet pendant la saisie | destination demandée |
| Jeton mort, depuis `/connexion`, `/vitrine`, `/profil` | une seule requête de renouvellement, `/connexion` avec « Votre session a expiré », aucune boucle |
| Bascule directe de A à B entre onglets | l'onglet relit `me/` avec la session de B |

`RequireAuth` et `LoginPage` lisent la même valeur (`hasSession`) : pas de renvoi sans fin. Depuis `/connexion` avec un jeton mort, un seul aller-retour par `/profil`.

### Se déconnecter
Atteignable en ligne, y compris profil en chargement ou en erreur (bouton inconditionnel, lu dans le code), et hors ligne si le profil a déjà été lu. Voir MINEUR 11.

### `session.spec.ts` « deux onglets »
Pas de perte réelle de couverture : la bascule directe reste testée par `SessionIsolation` (« autre compte connecté », « sans déconnexion ») et `tokens.test.ts` (« écriture par écriture »). Mutations détectées : cache par session retiré (8 échecs), événement de l'autre onglet ignoré (7), repère de session ignoré (2). Seul le passage en navigateur réel disparaît (MINEUR 10).

### Mutations
12, toutes détectées : les trois ci-dessus ; redirection de `LoginPage` retirée, sans `stillOnPage`, `from` ignoré, `from` non filtré ; `useStillOnPage` sans erreur explicite ou toujours vrai ; `basename` ajouté à `main.tsx` ; `useNearMe` sans `mounted` ou sans son rétablissement. Faites sur une copie.

### Problèmes nouveaux

#### [MINEUR] 6. La chute de la couverture des branches est un artefact de mesure
- **Où :** `frontend/src/lib/useStillOnPage.test.tsx:44-49`.
- **Observé :** `import.meta.glob(..., { query: '?raw', eager: true })` charge tout le code livré comme texte, et V8 compte ces modules. Des fichiers sans branche tombent à 0 ou 50 % (`brand.ts`, `cx.ts`), des lignes aussi (`useSession.ts` 87,5 %). Sans ce test : 1194 verts, lignes 99,12 %, branches 94,45 %. **Il ne manque pas de tests** (ni la fusion de `main` ni une exclusion ne sont en cause).
- **Attendu :** lire les sources avec `sourceFiles` et `read` de `src/test/sources.ts`.
- **Reproduire :** retirer ce troisième test et relancer `npm run test:cov`.

#### [MINEUR] 7. Écran vide après la connexion sur un réseau lent
- **Où :** `frontend/src/features/auth/LoginPage.tsx:286`.
- **Observé :** `<Navigate>` ne rend rien ; tant que le code de la destination n'est pas arrivé, le contenu est vide, sans squelette. Vérifié avec `ProfilePage-*.js` retardé de 3 s. Sur ae1a72a, le formulaire restait affiché.
- **Attendu :** rendre `PageSkeleton` avec `<Navigate>`.

#### [MINEUR] 8. Modification : une nouvelle saisie peut être perdue
- **Où :** `frontend/src/features/shop/ShopEditPage.tsx:33-35` (même logique dans `ShopCreatePage.tsx`, déduit).
- **Observé :** enregistrer, partir, revenir, retaper avant la réponse : la réponse de l'ancien envoi mène à `/vitrine` et la saisie disparaît. Cas étroit, introduit par `0fad82b`.
- **Attendu :** à décider ; rediriger seulement si le formulaire revenu est intact.

#### [MINEUR] 9. Handoff inexact sur `basename`
- **Où :** `docs/handoffs/FE-015-front.md` §7.
- **Observé :** « aucun test ne détecterait l'ajout d'un `basename` » : le troisième test échoue sur `<BrowserRouter basename=…>`. La baisse de couverture est chiffrée sans être expliquée.

#### [MINEUR] 10. Bascule directe entre onglets absente des parcours
- **Où :** `frontend/e2e/session.spec.ts:96-121`.
- **Attendu :** écrire la session de B dans le stockage depuis le second onglet et vérifier que le premier ne montre plus rien de A.

#### [MINEUR] 11. Hors ligne sans profil en mémoire, pas de « Se déconnecter » (antérieur)
- **Où :** `frontend/src/features/profile/ProfilePage.tsx:22-29` (non modifié).
- **Observé :** session enregistrée, profil jamais lu, réseau coupé : seuls le message hors ligne et l'apparence s'affichent. La branche n'aggrave pas le cas (se reconnecter exige le réseau), mais la déconnexion est désormais la seule voie pour changer de compte, et elle fonctionne hors ligne.

### Changement de comportement
Ouvrir `/connexion` en étant connecté mène au profil. Le handoff le signale « à valider » : la décision revient au responsable du projet.

### Non vérifié
Node 22 et la CI ; Firefox, Safari, appareils réels ; vrai backend ; `stryker` ; Lighthouse ; hors ligne avec le service worker actif ; agents de relecture spécialisés non lancés.
