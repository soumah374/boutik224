# Handoff FE-003 – Vitrine professionnelle (création, modification, affichage) et référentiels

**Agent :** frontend-react
**Branche :** feat/FE-003-vitrine-referentiels (depuis feat/FE-001-initialisation-frontend, 4f91142)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] Référentiels `communes`, `trades`, `categories` : hooks `useCommunes/useTrades/useCategories`, cache mémoire d'une heure (conservé 24 h), états de chargement (squelette) et d'erreur (« Réessayer »).
- [x] `GET /shops/mine/` : 404 = aucune vitrine, invitation à en créer une.
- [x] Création `POST /shops/` : 403 `not_professional`, 409 `shop_exists` (redirection vers la vitrine existante avec message), 400 `validation_error` affiché sous chaque champ, 429, 500.
- [x] Formulaire : nom, métiers (5 au plus), commune puis quartier, latitude/longitude (saisie, virgule acceptée, « Utiliser ma position »), horaires par jour (3 plages au plus), téléphone, WhatsApp.
- [x] Modification `PATCH /shops/{id}/` : seuls les champs modifiés sont envoyés ; 422 `shop_incomplete` (liste `details.missing`), 409 vitrine fermée, 403 `not_owner`.
- [x] Affichage : statut en français (Inscrite, Numéro vérifié, Active, Suspendue, Fermée), commune et quartier, métiers, horaires, lien WhatsApp.
- [x] Hors périmètre respecté : seule une note « Les photos et l'activation arrivent bientôt ».
- [x] Accessibilité : libellés, erreurs reliées par `aria-describedby`, `aria-invalid`, focus sur le premier champ en erreur (ou le message général), vitest-axe sur les trois pages.

## 2. Écrans et routes (toutes chargées à la demande)
| Route | Écran |
|-------|-------|
| `/vitrine` | Ma vitrine (ou invitation à créer) |
| `/vitrine/nouvelle` | Création |
| `/vitrine/modifier` | Modification (vitrine fermée : message, pas de formulaire) |
Entrée de navigation : lien « Ma vitrine » sur `/profil`, affiché au seul rôle `pro`.

## 3. Choix et décisions
- **ETag / 304** : le client `openapi-fetch` ne voit jamais un 304 (le navigateur revalide via le cache HTTP et rend un 200). Aucun `If-None-Match` manuel : il ferait remonter un 304 que le client traite comme une erreur. Le cache mémoire TanStack Query évite les rechargements pendant l'heure. Pas de persistance entre rechargements (la PWA hors ligne viendra plus tard).
- **Champs modifiés seulement** : on compare la saisie à la vitrine d'origine (valeurs normalisées : métiers triés, coordonnées en nombres, horaires sans jour vide). Un champ vidé part en `null`. Aucun changement : pas de requête, message « Aucune modification ».
- **WhatsApp en modification** : l'API ne renvoie que `whatsapp_url` ; le numéro (`+224…`) est retrouvé depuis `https://wa.me/224…`. Le lien affiché n'est rendu que s'il correspond à `https://wa.me/<chiffres>`.
- **Bornes de la Guinée** : constantes `GUINEA_BOUNDS` (`formModel.ts`) recopiées du schéma (lat 7,0 à 12,8 ; lng -15,2 à -7,5). Le type généré ne porte pas `minimum/maximum`.
- Statut `suspended` géré en plus des quatre demandés (il existe dans `ShopStatusEnum`).
- Messages d'erreur : `not_professional`, `shop_exists`, `not_owner` ajoutés dans `src/api/errors.ts` ; `shop_incomplete` et `invalid_transition` (spécifiques à ce formulaire) sont traités dans `formModel.ts`, car `invalid_transition` signifie aussi autre chose pour l'activation (FE-004).
- Bundle : JS initial 92 Ko gzip ; ShopForm 3,8 Ko ; les pages vitrine sont chargées à la demande (zod/RHF partagés avec la page de connexion).

## 4. Fichiers touchés hors de la feature (à signaler à FE-002)
- `src/api/errors.ts` : bloc `SHOP_MESSAGES` + une ligne de recherche (couche API non dupliquée).
- `src/routes/AppRoutes.tsx` : 3 routes lazy.
- `src/features/profile/ProfilePage.tsx` : lien « Ma vitrine » (rôle `pro`).
- `src/i18n/fr.json` : clés `shop.*` et `profile.myShop`.
- `src/styles.css` : style `a.button`.
- Nouveau helper de test : `src/test/shopMocks.ts` (exemples du schéma ; handlers à enregistrer par `server.use`, `server.ts` non modifié).
Conflits de fusion probables avec FE-002 : `AppRoutes.tsx`, `fr.json`, `ProfilePage.tsx`, `errors.ts` (zones adjacentes, résolution triviale).

## 5. Plan de test et preuves
| Cas | Fichier |
|-----|---------|
| Référentiels : chargement, cache partagé, erreur + relance | `referentialsApi.test.tsx` |
| Horaires : conversion, valeurs inattendues, validation (incomplète, ordre, chevauchement, > 3) | `hours.test.ts` |
| Ma vitrine : squelette, 5 statuts, WhatsApp, lien non sûr, fermée, 404, 500, 403, axe | `ShopPage.test.tsx` |
| Entrée de navigation (pro / client) | `shopNav.test.tsx` |
| Création : envoi complet / minimal, validation client, 5 métiers, quartiers par commune, bornes, virgule, géolocalisation (succès, refus, indisponible, absente), horaires, 400 par champ + focus, 403, 409, 429, 500, envoi lent, axe | `ShopCreatePage.test.tsx` (26) |
| Modification : préremplissage, diff, `null`, horaires, quartier, 422, 409, 403, 400, vitrine fermée, sans vitrine, axe | `ShopEditPage.test.tsx` (11) |
| Parcours complet navigateur (API simulée) | `e2e/shop.spec.ts` |

ROUGE (avant implémentation), commits `test(shop)` :
```
FAIL src/features/shop/hours.test.ts       Failed to resolve import "./hours"
FAIL src/features/shop/referentialsApi.test.tsx   Failed to resolve import "./referentialsApi"
FAIL ShopPage.test.tsx : 12 tests, ShopCreatePage.test.tsx : 26 tests en échec (module absent)
```
Modifications de tests après le rouge, expliquées : (1) test du cache des référentiels réécrit (mon wrapper recréait le `QueryClient`) ; (2) type de `mine()` dans ShopPage.test ; (3) renommage `useShop` → `mockMine` (règle des hooks ESLint). Aucune assertion affaiblie.

VERT : `npm test` 117 tests, couverture globale 98,7 % lignes (`features/shop` 99,2 %) ; `npm run lint`, `typecheck`, `build`, `api:check` OK ; `npx playwright test` 2 tests verts.

## 6. Écarts et questions sur le contrat (rien modifié côté backend)
1. **Format de `details` du 400** : le schéma ne le décrit pas. J'ai supposé `{champ: [messages]}` avec, pour `location` et `opening_hours`, des objets imbriqués (`{lat: [...]}`, `{mon: [...]}`) ; le premier message trouvé est affiché, le reste sinon sous un message général. À confirmer / documenter côté backend.
2. **403 de `GET /shops/mine/`** (« Accès refusé ») : code non documenté ; le front affiche « page réservée aux professionnels » sur tout 403.
3. **Position** : le schéma fixe lat/lng mais ne dit pas si les centroïdes de quartier doivent être proposés par défaut ; non fait.
4. `Shop.name` et `Shop.phone` ne sont pas `required` dans le schéma de lecture (types optionnels) ; le front tolère leur absence.
5. Le rôle `client` ne peut pas devenir `pro` (point ouvert du backend BE-020) : un client ne voit pas le lien, et reçoit le 403 s'il force l'URL.
6. Les 403/409 sont distingués par `code` ; `invalid_transition` sur PATCH est traduit « vitrine fermée » (seul cas documenté).

## 7. Dette
- Pas de persistance hors ligne des référentiels ni de la vitrine (PWA, plus tard).
- Les saisies `type="time"` dépendent du navigateur (24 h sur mobile).
- Pas de carte pour choisir la position.
