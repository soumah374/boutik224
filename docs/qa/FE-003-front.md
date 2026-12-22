# Rapport QA FE-003 – front

**Date :** 2026-12-22
**Commit examiné :** cf4316f (branche `feat/FE-003-vitrine-referentiels`, base 4f91142)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

Note : le diff contre `origin/feat/FE-001-initialisation-frontend` montre la suppression de `docs/qa/FE-001-front.md`. C'est un artefact : la base a reçu ad1dcec (rapport QA) après le départ de la branche. Rien à corriger, mais un rebase évitera la suppression au merge.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Référentiels (cache) + horaires | 34496bc | 6daca7d | oui |
| Page « Ma vitrine » + entrée de profil | 22dc352, 2cdeb33 | 4a91a52 | oui |
| Création de la vitrine | 03f0375 | c8d1104 | oui |
| Modification (PATCH) | a632efa | c8d1104 | oui |
| Parcours e2e | f4b35f9 | (test seul) | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée dans un worktree jetable à a632efa : `37 tests en échec` (« Unable to find a label with the text of: Nom de la vitrine », etc.), cohérent avec le handoff.

Tests modifiés après le rouge (vérifiés par `git diff <commit test> HEAD`) :
- `referentialsApi.test.tsx` : le test du cache a été réécrit avec un composant bascule dans un seul `AppProviders`. L'assertion `calls === 1` est conservée, et le test est plus fidèle (démontage puis remontage dans le même client). Rien n'est affaibli.
- `ShopPage.test.tsx` : `unknown` devient `object` (typage seulement).
- `ShopEditPage.test.tsx` : 3 lignes, renommage `useShop` en `mockMine`.
- `ShopCreatePage.test.tsx` : inchangé depuis 03f0375.

Mutation (copie jetable, `vitest run src/features/shop`) :
| Mutation | Résultat |
|----------|----------|
| `MAX_TRADES` 5 en 6 | tué (1 échec) |
| PATCH envoie tous les champs | tué (4 échecs) |
| suppression de `rel="noopener noreferrer"` | tué |
| `MAX_RANGES_PER_DAY` 3 en 4 | tué (2 échecs) |
| `staleTime` 1 h en 1 ms | tué |
| borne haute de latitude 12,8 en 15,8 | **SURVIT** (61/61 verts) |
| regex `WHATSAPP_URL` élargie à `^https://.*$` | **SURVIT** (61/61 verts) |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Install | `npm ci` | OK |
| Tests + couverture | `npm run test:cov` | 117 verts ; global 98,74 % lignes, 90,51 % branches ; `features/shop` 99,2 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Build | `npm run build` | OK ; JS initial `index` 91,7 Ko gzip (< 200 Ko) ; ShopForm 3,75 Ko ; pages chargées à la demande |
| Contrat | `npm run api:check` | client généré, pas de dérive |
| Audit | `npm audit --audit-level=high` | 12 vulnérabilités au total (2 high, 2 critical) ; `--omit=dev` : 1 modérée seulement, donc le reste vient des outils de dev |
| Playwright | `npx playwright test` | 2 verts (login, vitrine) |
| Lighthouse | non lancé | aucun changement de manifeste ni de service worker ; à faire en FE-xx PWA |

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---------|------|----|
| Référentiels en cache d'une heure, squelette, erreur + Réessayer | `referentialsApi.test.tsx`, test squelette/réessayer de `ShopCreatePage.test.tsx` | oui |
| 404 = invitation à créer | `ShopPage.test.tsx` | oui |
| 403 `not_professional`, 409 `shop_exists` + redirection, 400 par champ, 429, 500 | `ShopCreatePage.test.tsx` | oui |
| 5 métiers au plus | `ShopCreatePage.test.tsx` (désactivation + schéma) | oui |
| Bornes lat/lng | `it.each` : latitude 48,85 et longitude 2,35 seulement | partiel (voir M-1) |
| Horaires : 3 plages, ordre, chevauchement | `hours.test.ts`, `ShopCreatePage.test.tsx` | oui |
| PATCH : champs modifiés, `null` pour un champ vidé | `ShopEditPage.test.tsx` | oui |
| 422 `shop_incomplete` + `details.missing`, 409 fermée, 403 `not_owner` | `ShopEditPage.test.tsx` | oui |
| Statuts affichés, WhatsApp sûr | `ShopPage.test.tsx` | partiel (voir M-1) |
| Géolocalisation : succès, refus, indisponible | `ShopCreatePage.test.tsx` | oui (hors Guinée : mineur m-4) |
| Accessibilité : focus, `aria-describedby`, axe | trois pages | oui |

## 4. Vérifications contre le backend (`apps/shops`)
- **PATCH et `null`** (`api/serializers.py`) : `quartier`, `location`, `phone`, `whatsapp` acceptent `null` (`allow_null`) ; `opening_hours` n'accepte pas `null` mais le front envoie `{}`, accepté. `name` ne peut pas être vidé (le front le valide côté client). `trades: []` est accepté ; sur une vitrine active, le backend répond 422 `shop_incomplete` avec `missing` parmi `name`, `trades`, `quartier` (`services.py:126-134`), ce que le front traduit. Conforme.
- **Statut `suspended`** : il existe dans `ShopStatusEnum` (`openapi/schema.yml:2410`) et dans `models.py:32`. Rien d'inventé.
- **409** : `shop_exists` et `invalid_transition` sont deux codes distincts du backend (`errors.py`). Le front les distingue bien par `code`.
- **Format réel de `details` pour un 400** : `_validation_details` garde le dict DRF tel quel. Pour `location` et `opening_hours`, les validateurs lèvent un `ValueError` unique converti en `ValidationError(str)`, donc `details.location = ["Position hors de la Guinée."]` et `details.opening_hours = ["mon : plage invalide (…)"]`, sous forme de liste de chaînes, **jamais d'objet imbriqué** (`{lat: [...]}`, `{mon: [...]}`). Voir M-2.
- **WhatsApp** : `whatsapp_url = https://wa.me/<chiffres sans +>`. Le regex du front `^https://wa\.me/\d+$` est cohérent ; le lien est rendu par JSX (`href`), sans `innerHTML` (grep : aucun `innerHTML`, `console.`, `localStorage` dans `features/shop`).

## 5. Problèmes
### [MAJEUR] M-1 Bornes de position et filtre WhatsApp mal verrouillés par les tests
- **Où :** `frontend/src/features/shop/formModel.ts:18` (`GUINEA_BOUNDS`) ; `ShopPage.tsx:9` (`WHATSAPP_URL`) ; `ShopCreatePage.test.tsx:154-157`.
- **Observé :** passer la borne haute de latitude de 12,8 à 15,8 laisse les 61 tests verts. Seuls deux cas lointains (lat 48,85 ; lng 2,35) sont testés : aucune valeur aux limites, ni borne basse, ni lng minimum. Élargir le regex WhatsApp à `^https://.*$` laisse aussi tout vert : le test « lien non sûr » n'utilise pas une URL `https://` d'un autre domaine.
- **Attendu :** tests aux limites (7,0 / 12,8 / -15,2 / -7,5 acceptés ; juste en dehors refusés) et test d'une `whatsapp_url` `https://evil.example/…` non rendue comme lien.
- **Reproduire :** dans une copie, `sed -i '' 's/lat: \[7.0, 12.8\]/lat: [7.0, 15.8]/' formModel.ts && npx vitest run src/features/shop`.
- **Suivi :** tâche de test, sans impact production aujourd'hui (les valeurs de prod sont correctes).

### [MAJEUR] M-2 Le front suppose un format de `details` que le backend ne produit pas (champ `opening_hours`)
- **Où :** `formModel.ts:222-228` (`hoursDay` déduit de `Object.keys(hours)[0]`) ; `ShopCreatePage.test.tsx:287` (mock `location: { lat: [...] }`) ; handoff §6.1.
- **Observé :** le backend renvoie `opening_hours: ["mon : …"]` et `location: ["…"]` (liste de chaînes). Le jour reste donc indéterminé, `Object.keys(["…"])` donne `"0"`, et le front retombe sur `'mon'` : `aria-invalid` et le focus vont sur la première plage du lundi même si l'erreur concerne vendredi. Les tests qui simulent un 400 sur `location` et `opening_hours` utilisent le format imbriqué fictif, aucun le format réel. Le message affiché reste correct (le backend cite le jour dans le texte).
- **Attendu :** soit le test reprend le format réel (liste de chaînes) et le front accepte qu'aucun jour ne soit désigné, soit le backend ajoute un `details` par jour. Le schéma OpenAPI doit documenter le format du 400.
- **Gravité réduite :** la validation côté client reproduit les règles du serveur (ordre, chevauchement, 3 plages), donc ce 400 est rare. Dégradation gracieuse, pas de perte de donnée.
- **Suivi :** test avec le format réel ; documenter `details` du 400 côté backend (question déjà posée au handoff §6.1).

### [MINEUR] m-1 Messages d'erreur de l'API en dur dans `errors.ts`
- **Où :** `frontend/src/api/errors.ts:96-100` (`SHOP_MESSAGES`).
- **Observé :** textes français en dur hors de `fr.json`. C'est la convention existante de FE-001 (`MESSAGES`, ligne 82), donc pas une régression, mais elle s'étend.
- **Attendu :** à migrer vers `fr.json` avec les autres, en un seul lot (suivi FE-001).

### [MINEUR] m-2 Branche d'erreur de `ShopEditPage` non couverte
- **Où :** `ShopEditPage.tsx:50-56` (erreur de chargement et « Réessayer »), couverture 90,5 % ; `ShopPage.tsx:53-61` en branches.
- **Attendu :** un test (erreur 500 puis relance) sur la page de modification, comme pour la création.

### [MINEUR] m-3 Statut inconnu étiqueté « Inscrite »
- **Où :** `ShopPage.tsx:53` : `shop.status ?? 'registered'`. Un statut absent est présenté comme « Inscrite », ce qui est trompeur ; un statut inconnu afficherait la clé de traduction brute.
- **Attendu :** libellé neutre pour l'absence ou l'inconnu.

### [MINEUR] m-4 Position géolocalisée hors de Guinée acceptée sans retour immédiat
- **Où :** `ShopForm.tsx:109-116` : `setValue('lat'|'lng')` sans `shouldValidate`. Une position hors de la Guinée (VPN, mauvaise précision) est écrite et l'erreur n'apparaît qu'à l'envoi ; aucun test ne couvre ce cas. Les cas refus (code 1), indisponible et absente sont bien couverts ; le délai dépassé (code 3) passe par le message générique « failed ».
- **Attendu :** validation à l'écriture, ou test de l'erreur au submit.

### [MINEUR] m-5 Lien « Ma vitrine » : conflit de fusion à prévoir
- Fichiers partagés lus en entier (diffs lus : `AppRoutes.tsx`, `ProfilePage.tsx`, `styles.css`, `errors.ts`, `fr.json` en ajout seul, aucune ligne supprimée) : aucune régression. Les modifications sont des ajouts adjacents à ce que FE-002 et FE-004 toucheront : conflits textuels probables dans `AppRoutes.tsx` (bloc de routes sous `RequireAuth`), `ProfilePage.tsx` (juste avant le bouton de déconnexion), `fr.json` (fin de fichier) et `errors.ts` (après `MESSAGES`), résolution triviale. Le premier qui fusionne doit lancer `npm test` après résolution.

## 6. Points évalués sans défaut
- **ETag** : le choix de ne pas envoyer `If-None-Match` est correct. Le backend envoie `ETag` et `Cache-Control: public, max-age=…` (`referentials/api/views.py:30-31`) ; le navigateur revalide seul et rend un 200 au client. Un en-tête manuel ferait remonter un 304 que `openapi-fetch` traiterait en erreur. Limite assumée : le cache mémoire est perdu au rechargement (pas de hors-ligne, voir dette handoff §7).
- **Réseau lent** : squelettes (`role="status"`, `aria-busy`), « Réessayer » sur référentiels et sur `GET /shops/mine/`, bouton désactivé pendant l'envoi, pages chargées à la demande.
- **Sécurité** : aucune donnée personnelle dans console, URL ou `localStorage` ; lien WhatsApp filtré par regex, `rel="noopener noreferrer"` (test tué par mutation) ; 403 de `GET /shops/mine/` géré.
- **Accessibilité** : libellés, `aria-describedby`, `aria-invalid`, focus sur la première erreur, axe sur les trois pages.
- **Accès** : le rôle `client` ne voit pas le lien ; en forçant l'URL il reçoit le message « réservé aux professionnels ».

## 7. Tâches de suivi proposées
1. Tests aux limites des bornes de position et URL WhatsApp non sûre en `https` (M-1).
2. Documenter le format de `details` du 400 dans le schéma OpenAPI et aligner les tests (M-2).
3. Migrer `MESSAGES` et `SHOP_MESSAGES` vers `fr.json` (m-1, avec le suivi FE-001).
4. Test d'erreur et relance sur la page de modification ; libellé de statut inconnu ; validation de la position géolocalisée (m-2 à m-4).
5. Rebaser sur FE-001 (ad1dcec) avant le merge ; lancer Lighthouse mobile lors du premier lot PWA.
