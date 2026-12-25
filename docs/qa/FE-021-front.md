# Rapport QA FE-021 – front

**Date :** 2026-12-25
**Commit examiné :** `fb545cd` (branche `feat/FE-021-realisations-vitrine`, comparée à `origin/main`)
**VERDICT FINAL : APPROUVÉ** (contre-revue de `4ffdadf`, en fin de rapport)
BLOQUANT : 0 · MAJEUR : 1 (préexistant) · MINEUR : 2

Les sections 1 à 6 décrivent la première revue de `fb545cd`, qui avait rejeté la tâche (1 BLOQUANT, 1 MAJEUR, 4 MINEUR).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Section « Réalisations », états, « Ma vitrine » | `2d0b0c3` | `22750b1` | oui |
| Lecture en visiteur (session ni envoyée ni renouvelée) | `97b61ce` | `22750b1` | oui (voir MINEUR 2) |

Preuve d'échec initiale présente et cohérente : oui pour `2d0b0c3` (rejouée : 13 échecs, 251 réussites, comme annoncé) ; non reproductible telle que décrite pour `97b61ce` (MINEUR 2).

Le commit `feat` ne modifie aucun test. Les tests adaptés (`ShopDesign`, `PublicShopPage`, `ShopCreatePage`) suivent un changement voulu (texte de la note, fin des réalisations d'exemple, second `role="status"`) sans affaiblir la vérification. Aucun `skip`.

### Mutations (copie temporaire, `Realizations.test.tsx`)
| Mutation | Détectée |
|----------|----------|
| `client.ts` sans la condition `credentials === 'omit'` | oui |
| Propriétaire lu en visiteur | oui |
| Sans contrôle du protocole `http(s)` | oui |
| Sans borne de 30 | oui |
| 404 non traitée | oui |
| Largeur maximale au lieu de la largeur réelle | oui |
| Image principale = la première | oui |
| Sans branche hors ligne | oui |
| Clé de cache sans `asOwner` | **non** |
| Légende non bornée à 200 caractères | **non** |
| Photos retirées quand une relecture échoue (`data && !isError`) | **non** |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npx vitest run --coverage --maxWorkers=3` | 1re exécution, machine saturée : 5 échecs (délais de 5 s) sur des fichiers non touchés, 128/128 à la relance seule. 2e exécution complète : 68 fichiers, 1281 verts ; 99,11 % lignes, 92,38 % branches |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Sécurité (audits) | `npm audit --audit-level=high` | échec : 2 high, 2 critical, outils de développement seulement, `package-lock.json` inchangé (MAJEUR). `--omit=dev` : 1 moderate |
| Migrations | sans objet | |
| Contrat OpenAPI | `npm run api:generate` puis `git diff` | client à jour, schéma non modifié. schemathesis non lancé (pas de backend) |
| Bundle / Lighthouse | `npm run build` | JS initial 112,55 Ko gzip ; aucune donnée d'exemple dans `dist/`. Lighthouse non lancé |
| Playwright | `npx playwright test --workers=3` | 225 parcours, 219 verts au premier passage ; les 6 échecs (`cards`, `session-reload`) passent à la relance (`session-reload` : 6/6 avec `--timeout=90000`, MINEUR 4) |

`src/api/client.test.ts` (« 401 arrivé après l'échec du refresh ») n'a pas échoué.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Section sous la fiche, cotes du modèle (180 px, 1/2/3 colonnes), ordre de l'API | `Realizations.test.tsx` « les photos dans l'ordre de l'API » ; `vitrine-maquette.spec.ts` « réalisations de l'API » (360, 768, 1280) | **non sur Chrome < 120 et Safari < 17** (BLOQUANT) |
| Aucune réalisation : aucune section | « aucune réalisation : aucune section » | oui |
| Chargement, panne avec « Réessayer », hors ligne | « panne », « réponse illisible », « hors ligne » ; chargement seulement par la disparition du squelette | oui |
| Page publique en visiteur | « se lisent comme un visiteur » ; `public-shop.spec.ts` « une session périmée » | oui |
| « Ma vitrine » avec la session, avant publication | « le propriétaire voit les siennes » (`phone_verified`) ; `ShopDesign` pour les notes par statut | oui |
| Ni photo ni légende gardée sur le téléphone | « hors ligne » (stockage) ; lecture du code : hors `shopCache`, aucun cache d'API dans le service worker | oui |
| Plus de réalisations d'exemple sur une vitrine de l'API | « sans exemple à côté », `PublicShopPage` « démonstration » | oui |

`client.ts` : seul `useRealizations` passe `credentials: 'omit'` ; une `Request` vaut `same-origin` par défaut, les autres appels sont donc inchangés ; la condition est limitée aux GET. La session périmée reste en place (test et parcours).

## 4. Problèmes
### [BLOQUANT] La galerie tombe en panne sur les téléphones sans `URL.canParse`
- **Où :** `frontend/src/features/shop-public/useRealizations.ts:23`
- **Observé :** `URL.canParse` n'existe qu'à partir de Chrome 120, Safari 17 et Firefox 115. Ailleurs, l'appel lève un `TypeError` dans `queryFn` : toute vitrine qui a au moins une réalisation affiche « Une erreur est survenue. Réessayez. » et un « Réessayer » qui ne peut pas aboutir.
- **Attendu :** les photos s'affichent. `vite.config.ts` ne fixe pas `build.target` (défaut de Vite 6 : Chrome 87, Safari 14) et le reste de `src` ne demande pas mieux que Chrome 105 / Safari 15.4 environ (`:has`, `Object.hasOwn`, `.at`). Ce seul appel relève le seuil et exclut par exemple les iPhone restés sous iOS 16. Aucune liste de navigateurs pris en charge n'est écrite dans le dépôt.
- **Reproduire :** test de rendu de `/shops/7` avec `URL.canParse = undefined` et une réalisation valide ; texte obtenu : `RéalisationsUne erreur est survenue. Réessayez.Réessayer`, aucune image.
- **Correction suggérée :** `try { url = new URL(value) } catch { return undefined }`, avec le test ci-dessus écrit d'abord.

### [MAJEUR] `npm audit --audit-level=high` échoue (préexistant)
- **Où :** `frontend/package-lock.json` (non modifié par FE-021)
- **Observé :** `vitest` et `tinypool` (critical), `jsdom` et `parse5` (high).
- **Attendu :** audit vert. Dépendances de développement, rien n'est livré au navigateur : à traiter dans une tâche à part.
- **Reproduire :** `cd frontend && npm audit --audit-level=high`

### [MINEUR 1] Trois règles sans test
- **Où :** `useRealizations.ts:60` (clé public / propriétaire), `useRealizations.ts:46` (légende bornée), `Realizations.tsx:24` (photos gardées à l'écran si une relecture échoue)
- **Observé :** les trois mutations passent les 11 tests.
- **Attendu :** un test par règle.

### [MINEUR 2] La preuve rouge de la lecture en visiteur ne correspond pas au commit
- **Où :** `docs/handoffs/FE-021-front.md`, « Preuve rouge » ; commit `97b61ce`
- **Observé :** le handoff annonce « un renouvellement au lieu de zéro ». À `97b61ce`, le test échoue sur « Unable to find an element with the text: Boubou » (11 échecs sur 11, la fonction n'existe pas encore). `22750b1` suit d'une seconde.
- **Attendu :** une sortie rouge issue d'un commit, ou dire qu'elle a été relevée sur un état non commité. La mutation montre que le test protège bien la règle.

### [MINEUR 3] Squelette qui disparaît sur les vitrines sans réalisation
- **Où :** `frontend/src/features/shop-public/Realizations.tsx:48`
- **Observé :** pendant le chargement, trois lignes sans titre apparaissent sous la fiche puis disparaissent si la galerie est vide (le cas de toutes les vitrines tant que l'ajout n'existe pas) ; ce qui suit remonte.
- **Attendu :** à arbitrer : rien pendant le chargement, ou accepter le décalage.

### [MINEUR 4] Parcours et tests sensibles à la charge (préexistant)
- **Où :** `frontend/e2e/session-reload.spec.ts:85` et `:101`, `frontend/e2e/cards.spec.ts`, cinq fichiers Vitest non touchés
- **Observé :** délais dépassés sur machine chargée (charge 20 à 60 pour 12 cœurs). `:101` échoue aussi sur `origin/main` construit à part ; `:85` y passe en 12,6 s environ, comme sur la branche, pour un délai total de 30 s. La relance de `:85` sur la branche a échoué deux fois à 30 s avant de passer avec 90 s. Playwright a aussi abandonné deux fois le démarrage de ses serveurs (120 s).
- **Attendu :** `test.setTimeout` adapté aux attentes réelles de ces parcours.

## 5. Tâches de suivi proposées
- Mettre à jour les dépendances de test (`vitest`, `jsdom`).
- Écrire la liste des navigateurs pris en charge et fixer `build.target` en conséquence.
- Allonger le délai des parcours de renouvellement de session.

## 6. Non vérifié
- Navigateur ancien réel (le défaut est simulé en retirant `URL.canParse`).
- Lighthouse mobile, backend réel (CORS et adresses des médias), schemathesis.
- Node 22 (exécution sous Node 21, alors que `package.json` demande 22 ou plus).
- Comparaison visuelle avec les images du modèle Lovable : seules les cotes mesurées par Playwright font foi.
- F-11 : `docs/specs/` n'est pas dans le dépôt.

## Contre-revue (`fb545cd...4ffdadf`)
**Date :** 2026-12-25 · **VERDICT : APPROUVÉ**

### Constats de la première revue
| Constat | État | Vérification |
|---------|------|--------------|
| BLOQUANT `URL.canParse` | corrigé | à `7f1ecd9` (test seul) : 1 échec, 14 réussites ; vert avec `4ffdadf`. Revenir à `URL.canParse` ou ôter le `try` fait échouer le test |
| MAJEUR `npm audit` | ouvert, préexistant, hors tâche | non rejoué, `package-lock.json` non modifié |
| MINEUR 1, règles sans test | corrigé | clé sans `asOwner`, légende non bornée, photos retirées après échec : chaque mutation fait échouer un test |
| MINEUR 2, preuve rouge | corrigé | le handoff dit sur quel état le rouge a été relevé |
| MINEUR 3, squelette | laissé, accepté | raison dans le handoff ; en production, seule la barre d'actions suit la section |
| MINEUR 4, tests sensibles à la charge | ouvert, préexistant | à suivre hors tâche |

Ordre TDD du correctif : `test` (`7f1ecd9`) avant `fix` (`4ffdadf`). Les trois tests du MINEUR 1 sont des tests de caractérisation, verts dès l'écriture, comme le handoff l'indique. Aucun test existant affaibli.

Le seul autre `URL.canParse` du JS livré vient de `zod`, qui vérifie sa présence avant de l'appeler.

### Résultats
| Vérification | Résultat |
|--------------|----------|
| `vitest run src/features/shop-public src/features/shop src/api/client.test.ts --maxWorkers=3` | 14 fichiers, 331 verts |
| `npm run lint`, `npm run typecheck` | sans erreur |
| `playwright test e2e/public-shop.spec.ts e2e/vitrine-maquette.spec.ts --workers=3` | 47 verts, sur des serveurs `preview` construits et lancés à la main : le démarrage par Playwright a dépassé 120 s au premier essai (machine chargée) |

Remarque : la section « Résultats » du handoff donne encore les totaux d'avant les quatre tests ajoutés.

### Non vérifié
- Suite Vitest complète, couverture et suite Playwright complète sur `4ffdadf` : laissées à la CI.
- Navigateur ancien réel : l'absence de `URL.canParse` est simulée.
- Les points de la section 6 restent ouverts (Lighthouse, backend réel, schemathesis, Node 22, comparaison visuelle, F-11).
