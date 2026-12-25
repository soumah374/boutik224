# Rapport QA FE-016 – front

**Date :** 2026-12-25
**Commit examiné :** ac15d21be552fad7f9e0c8b0d7139e7af851fe51 (`feat/FE-016-page-en-chargement`, `git diff origin/main...HEAD`)
**VERDICT : REJETÉ** à la première revue ; contre-revue de e0f34a2 : REJETÉ ; **deuxième contre-revue de f69c097, en fin de rapport : APPROUVÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Appui signalé, contenu jamais vide, fin de session | bd7be4c | 202c999 | oui |
| Saisie reprise, déconnexion hors ligne | f6871f6, 59538fe | 202c999 | oui |
| Bascule A vers B, mesures de la barre | dabb43c | 202c999 (comportement existant pour A vers B) | oui |

Preuve d'échec initiale présente et cohérente : **oui, rejouée** (le handoff n'en donne qu'un résumé, voir MINEUR 4). Sur une extraction de dabb43c : 12 tests en échec sur 1289, aux endroits annoncés. Deux fichiers de plus ne se chargent pas, faute de `backend/` dans l'extraction.

L'assertion modifiée de `HomeLeave.test.tsx` suit le changement voulu (adresse changée avant l'écran). Aucun `skip`.

## 2. Résultats automatiques
Node 21.0.0 (le projet demande 22). Charge de la machine : 22 à 100.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npx vitest run --coverage --maxWorkers=6` | 70 fichiers, 1300 verts ; lignes 99,16 %, branches 94,41 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité | `npm audit --audit-level=high` | **code 1** : 12 vulnérabilités (hors branche, MINEUR 5) |
| Contrat | `npm run api:check` | OK, aucun écart |
| Build / bundle | `npm run build` | OK ; `index` 112,89 Ko gzip |
| Playwright | `CI=1 npx playwright test --workers=2` | 231 passed ; 4173/4174 libres avant et après |
| Lighthouse | | non lancé |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Appui signalé sur réseau lent, de façon accessible | `pageLoading.test.tsx`, `page-loading.spec.ts` | oui |
| Contenu jamais vide après la connexion | `pageLoading.test.tsx` (deux premiers) | oui |
| Saisie reprise avant la réponse, modification et création | `ShopEditPage.test.tsx`, `ShopCreatePage.test.tsx` | **non** (BLOQUANT 1) |
| « Se déconnecter » hors ligne, profil jamais lu | `ProfilePage.test.tsx` | oui, rejoué dans Chromium |
| Fin de session et page publique demandée | `sessionEnd.test.tsx`, `page-loading.spec.ts` | oui |
| Bascule directe A vers B | `session.spec.ts` | oui |
| `useStillOnPage.test.tsx` lit par `sources.ts` | couverture des branches 94,41 % | oui |
| Handoff FE-015 §7 corrigé | relu | oui |

### Parcours dans Chromium (version construite, API simulée)
| Cas | Résultat |
|---|---|
| Session finie sur `/vitrine`, code de la connexion retenu | 2 changements d'adresse, 1 appel, barre affichée puis `/connexion` ; pas de boucle |
| Appui, retour, avant, avec le code retenu | adresse et barre cohérentes à chaque étape |
| Déconnexion hors ligne, profil jamais lu, service worker actif ou bloqué | accueil en moins de 0,9 s, jeton effacé. Service worker bloqué : message hors ligne à la place de l'accueil (attendu) |
| Échec du premier envoi en création, après retour et nouvelle saisie (Vitest) | la saisie reste, le second envoi est un POST, `/vitrine` |

## 4. Problèmes

### [BLOQUANT] 1. La saisie reprise puis envoyée avant la première réponse est perdue
- **Où :** `frontend/src/features/shop/ShopForm.tsx:99` (`draft.typed = false` à chaque envoi), `ShopEditPage.tsx:40-45`, `ShopCreatePage.tsx:46` et `:103-119`.
- **Observé :** la personne enregistre, part, revient, retape et **appuie sur le bouton** (actif dans la nouvelle instance) avant la première réponse. Le second envoi remet `draft.typed` à `false` : la réponse au premier redirige vers `/vitrine` avec une notice de réussite.
  - **Modification :** si le second PATCH échoue ensuite (500, coupure), la saisie est perdue et aucune erreur n'est montrée.
  - **Création :** perte à tout coup dès que le serveur refuse le second POST (409 `shop_exists`). Deux POST, aucun PATCH, la nouvelle saisie disparaît. Si le 409 arrive le premier, `ShopCreatePage.tsx:112` redirige aussi (lu dans le code).
- **Attendu :** la nouvelle saisie n'est pas perdue (critère 3). Le handoff annonce « un PATCH au lieu d'un second envoi refusé en 409 » : ce n'est vrai que si l'envoi suit la première réponse.
- **Reproduire :** `qa_scratch/FE-016/ShopEditPage.qa.test.tsx` (« QA A ») et `ShopCreatePage.qa.test.tsx` (« QA B »), copiés sur les fichiers de même nom dans une copie du frontend, puis `npx vitest run -t "QA " src/features/shop`. Les deux échouent : « Unable to find a label with the text of: Description ».
- **Antérieur :** les mêmes tests échouent aussi sur `origin/main`. Le défaut n'est pas introduit, mais la tâche devait le fermer.
- **Piste :** garder dans `shopDraft` le numéro (ou la promesse) du dernier envoi ; seul le dernier envoi redirige. En création, un second envoi attend le premier puis fait un PATCH. Tester le second envoi avant la réponse, réussi et en échec.

### [MAJEUR] 1. `useNavigationType()` vaut toujours « POP » dans toutes les pages
- **Où :** `frontend/src/routes/AppRoutes.tsx:33` (`<Routes location={shown}>`). Touche `features/loyalty/CardList.tsx:32` et `demo/useReturnToPlace.ts:21`.
- **Observé :** React Router impose `navigationType: "POP"` quand `Routes` reçoit la propriété `location`. « Mes cartes », ouvrir la dernière carte, « Accueil », puis « Mes cartes » : le focus saute sur la carte ouverte et la page défile à sa hauteur (Chromium, `build:demo` : focus `demo-mariam`, `scrollY` 1027). Sur `origin/main`, aucun élément ne prend le focus.
- **Attendu :** « Une arrivée par la navigation ne déplace rien » (`CardList.tsx`).
- **Portée :** développement et démonstration seulement aujourd'hui ; la vraie page de fidélité en héritera. L'accueil de démonstration est protégé par sa comparaison de clé.
- **Reproduire :** `qa_scratch/FE-016/qa_navtype.test.tsx`, copié dans `frontend/src/` : échoue sur la branche, passe sur `origin/main`.

### [MINEUR] 1. Cinq mutations survivent à Vitest
19 mutations sur une copie, 14 détectées (la suppression de la garde de `RequireAuth` l'est par un blocage de la suite, sans échec lisible), 5 survivent :
- `Redirect.tsx` sans `<PageSkeleton />` (les gardes des appelants couvrent déjà ce cas) ;
- `PageLoading.tsx` : délai de 150 ms mis à 0 ;
- `PageLoading.tsx` : `setLate(false)` retiré (le second appui clignote sans délai) ;
- `ShopForm.tsx:63` : `typed` non remis au démontage ;
- `ShopCreatePage.tsx:104` : `setInitial(values)` retiré. Sans lui, un champ effacé après la création ne serait pas envoyé : un test manque.

Playwright n'a pas été lancé sur les mutations.

### [MINEUR] 2. La personne revenue sur la page ne sait rien du premier envoi
- **Où :** `ShopEditPage.tsx:26-45`, `ShopCreatePage.tsx:100-119`.
- **Observé :** le message et les erreurs vont à l'instance démontée. Échec du premier envoi : aucune alerte (rejoué en création). En modification, le formulaire revenu garde les anciennes valeurs, après réussite comme après échec ; après un échec, le champ changé au premier envoi n'est pas renvoyé (lu dans le code).

### [MINEUR] 3. Double appui pendant le chargement : entrée d'historique en double (antérieur)
- **Observé :** deux appuis sur « Mes cartes » avec le code retenu : `history.length` 4 au lieu de 3, et le premier retour ne change rien à l'écran. Identique sur `origin/main`.
- **Attendu :** remplacer l'entrée quand l'adresse visée est déjà la courante.

### [MINEUR] 4. Handoff incomplet
- **Où :** `docs/handoffs/FE-016-front.md`.
- **Observé :** la sortie des échecs initiaux n'est pas jointe ; la ligne « Même chose à la création » est à corriger avec le BLOQUANT 1.

### [MINEUR] 5. `npm audit --audit-level=high` échoue (hors branche)
- 12 vulnérabilités (8 modérées, 2 hautes, 2 critiques) ; `package-lock.json` non modifié.

## 5. Tâches de suivi proposées
- BLOQUANT 1 et MAJEUR 1 avant la fusion.
- Tests des mutations survivantes.
- Mise à jour des dépendances.

## Non vérifié
Node 22 et la CI ; Firefox, Safari, téléphone réel ; lecteur d'écran réel (zone `aria-live` et axe seulement) ; vrai backend ; `stryker` (mutations manuelles) ; Lighthouse ; barre à 320 px et police à 200 % au-delà du parcours existant ; fusion avec un `origin/main` plus récent que celui du dépôt local ; agents de relecture spécialisés non lancés.

---

## Contre-revue – corrections

**Date :** 2026-12-25
**Commit examiné :** e0f34a2 (`c35ca38` test, `6797244` fix, `e0f34a2` handoff ; `git diff ac15d21..HEAD`)
**VERDICT : REJETÉ**
BLOQUANT : 1 (nouveau) · MAJEUR : 0 · MINEUR : 5

### Sort des constats
| Constat | État | Vérification |
|---|---|---|
| BLOQUANT 1, nouvel envoi avant la réponse | **corrigé** | scénarios adaptés à la file : PATCH ou second POST en échec, la saisie et l'alerte restent ; hors ligne, les deux envois partent dans l'ordre |
| MAJEUR 1, type de navigation « POP » | **corrigé** | Chromium, `build:demo` : « Mes cartes » et accueil (retour du téléphone et navigation) identiques à `origin/main` |
| MINEUR 1, mutations survivantes | en partie | `setInitial` à la création désormais détecté ; les quatre autres non rejouées |
| MINEUR 2, premier envoi sans retour visible | reporté (documenté) | |
| MINEUR 3, double appui ; MINEUR 5, `npm audit` | reportés (antérieurs) | |
| MINEUR 4, handoff | corrigé | rouge de c35ca38 rejoué : `3 failed, 66 passed (69)`, comme annoncé |

### [BLOQUANT] 2. Un envoi en file part avec la session du compte suivant
- **Où :** `frontend/src/features/shop/shopDraft.ts:23-31` (`last.then(work)`) ; `ShopCreatePage.tsx:47-55`. La session est lue par `client.ts` au départ de la requête, donc après l'attente.
- **Observé :** A envoie, part, revient, retape et renvoie ; le second envoi attend. Un autre onglet ouvre la session de B (parcours « A remplacé directement par B » de cette tâche). Quand la première réponse arrive, le second envoi part **avec le jeton de B** et la saisie de A.
  - Chromium, deux onglets, première réponse en 500 : `POST /shops/` `Bearer access-a` « Vitrine de A », puis `POST /shops/` `Bearer access-b` « Seconde saisie de A ». Un serveur qui accepte crée chez B une vitrine avec les données de A (nom, et téléphone ou position s'ils sont resaisis).
  - Première réponse réussie : `PATCH /shops/7/` (vitrine de A) avec le jeton de B (Vitest) ; un contrôle d'accès serveur doit le refuser.
  - Fin de session sans autre compte : le second POST part sans jeton.
- **Attendu :** « les envois en attente de la session précédente restent sans effet » (`AppProviders.tsx`). Aucune écriture au nom d'une autre session.
- **Introduit par 6797244 :** avant la file, les deux envois partaient aussitôt, avec le jeton de A (rejoué sur c35ca38).
- **Fenêtre :** tant que la première réponse est attendue (délai du client : 20 s). Étroite, mais écrit des données personnelles sur un autre compte.
- **Reproduire :** `npm run build && npx vite preview --port 4310 --strictPort`, puis `node qa_scratch/FE-016/deux-onglets-file.cjs "$PWD"` depuis `frontend/`.
- **Piste :** dans `send`, retenir `tokens.sessionId()` à l'appel et abandonner `work` s'il a changé ; tester le changement de compte et la fin de session, avec première réponse réussie et en échec.

### [MINEUR] 6. Deux gardes de la création ne sont pas testées
- **Où :** `ShopCreatePage.tsx:50`.
- **Observé :** retirer `known.status === 'closed'` ou `known.id !== draft.createdId` laisse 500 tests verts (`features/shop`, `features/auth`, `features/home`, `routes`, `lib`). Aucun test « vitrine fermée puis recréée ». La page redirige déjà une vitrine fermée avant l'ouverture du formulaire : la première garde ne sert que si la fermeture survient formulaire ouvert.
- **Mutations de la contre-revue :** 8, 6 détectées (file retirée, file bloquée après échec, réponse dépassée qui redirige, saisie ignorée, `setInitial`, contexte non différé).

### Contrôles (Node 21.0.0)
| Vérification | Résultat |
|---|---|
| `vitest run --coverage` | 71 fichiers, 1306 verts ; lignes 99,13 %, branches 94,43 % |
| `lint`, `typecheck`, `api:check`, `build` | OK ; `index` 112,90 Ko gzip |
| `CI=1 npx playwright test --workers=2` | 231 passed ; 4173/4174 libres avant et après |

Redirections et historique rejoués dans Chromium : pas de boucle à la fin de session, retour et avant cohérents, déconnexion hors ligne effective. Premier envoi sans réponse : la file repart après le délai du client (Vitest, délai réduit à 2 s).

`AppRoutes` dépend maintenant d'une seconde API interne (`UNSAFE_LocationContext`) : la mutation correspondante est détectée.

### Non vérifié
Les points de la première revue ; vrai backend (réponses à un PATCH ou un POST sous un autre compte) ; vitrine fermée puis recréée en conditions réelles (lu et muté seulement).

---

## Deuxième contre-revue

**Date :** 2026-12-25
**Commit examiné :** f69c097 (`409b4a8` test, `37c9bc9` fix, `f69c097` handoff ; `git diff e0f34a2..f69c097`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

### Sort des constats
| Constat | État | Vérification |
|---|---|---|
| BLOQUANT 2, envoi en file sous une autre session | **corrigé** | Chromium, deux onglets : un seul `POST`, avec `access-a` ; scénarios Vitest ci-dessous |
| MINEUR 6, gardes de la création non testées | corrigé | les deux mutations font chacune échouer un test |

TDD : `409b4a8` précède `37c9bc9`. Rouge rejoué : `4 failed, 47 passed (51)`, comme annoncé. Les deux tests du MINEUR 6 couvrent un code existant et passent dès l'écriture.

### Effets de bord cherchés (Vitest, scénarios temporaires)
| Cas | Résultat |
|---|---|
| Autre compte ou fin de session, premier envoi réussi ou en échec | le second envoi ne part pas |
| Modification (PATCH) en file, puis changement de compte | le second ne part pas |
| Hors ligne, envoi suspendu, changement de compte, retour du réseau | rien ne part |
| Session de B écrite dans le stockage, évènement pas encore reçu | le second envoi part avec le jeton de A, jamais celui de B |
| Après le changement, B crée sa vitrine | formulaire vide, seule la saisie de B part |
| Sans changement de session : PATCH ou POST en échec, hors ligne, premier envoi sans réponse | inchangé : saisie et alerte gardées, envois dans l'ordre |

L'envoi abandonné lève `SessionChanged` dans un formulaire déjà démonté (tout changement de session recrée l'écran) : aucune erreur non gérée constatée.

Mutations : 5 utiles, 5 détectées (garde de session retirée, session retenue au tour et non à l'appel, abandon même sans changement, vitrine fermée, identité de la vitrine).

### Contrôles (Node 21.0.0, charge 37 à 48)
| Vérification | Résultat |
|---|---|
| `vitest run --coverage --maxWorkers=4` | 71 fichiers, 1312 verts ; lignes 99,16 %, branches 94,47 % |
| Même commande, `--maxWorkers=6` | 3 échecs sur 1312 (éléments non trouvés dans le délai d'une seconde : `LoginBlocked`, deux premiers rendus de vitrine), verts à 4 processus |
| `ShopCreatePage.test.tsx` répété 5 fois | 51 verts à chaque fois |
| `lint`, `typecheck`, `api:check`, `build` | OK ; `index` 112,90 Ko gzip |
| Playwright, `CI=1 --workers=2`, ports 4320 et 4321, sur une copie | 231 passed |

Redirections, retour et avant, déconnexion hors ligne rejoués dans Chromium sur 4310 : inchangés.

### Restent ouverts (non bloquants)
- MINEUR 1 : quatre mutations de la première revue, non rejouées ; aucun test ajouté à leur sujet.
- MINEUR 2 : premier envoi en échec sans retour visible sur le formulaire retrouvé.
- MINEUR 3 : double appui en double dans l'historique (antérieur).
- MINEUR 5 : `npm audit` (antérieur).

### Non vérifié
Node 22 et la CI ; Firefox, Safari, appareils réels ; vrai backend ; Lighthouse ; `stryker` ; fusion avec un `origin/main` plus récent que celui du dépôt local.
