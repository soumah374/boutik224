# Handoff BE-062-a – écrans : métier désactivé toujours visible

**Agent :** frontend-react · **Branche :** `feat/BE-062-a-metier-desactive-visible` · **Statut :** PRÊT POUR QA
**Fiche :** points 2 et 3 · **API :** `docs/handoffs/BE-062-a.md` (approuvée) · Aucune demande au backend pour les métiers.

## 1. Écrans et parcours
- **Vitrine publique et « Ma vitrine » :** les métiers sont nommés d'après `trade_details`, désactivés compris, sans
  mention pour le visiteur. Sans ce champ (copie ancienne, API plus ancienne), repli sur `/ref/trades/` comme avant.
- **Hors ligne :** la copie du téléphone garde les libellés (`sanitize` les valide : code, libellé, 10 au plus).
  `shopCache.ts` est inchangé : il passe déjà par `sanitize`.
- **Modifier ma vitrine :** un métier désactivé détenu est coché, suivi de « (désactivé) », avec la règle sous la
  liste (« une fois retiré et enregistré, il ne peut plus être repris ») reliée à la case (`aria-describedby`).
  Il compte dans les 5, reste recochable tant que rien n'est enregistré, puis disparaît.
- **Commune et quartier désactivés détenus :** proposés et signalés de la même façon tant qu'ils sont enregistrés
  ou sélectionnés ; une commune désactivée n'offre que le quartier détenu.
- `trade_details` n'est jamais envoyé. Règles des choix : `features/shop/formChoices.ts`.

## 2. Critères -> tests
| Critère | Tests |
|---|---|
| Libellé affiché au public et au propriétaire | `shop-public/DeactivatedTrade.test.tsx` (public, propriétaire, référentiel en erreur) ; `e2e/public-shop.spec.ts` |
| Hors ligne, anciennes copies, champ absent ou mal formé | `DeactivatedTrade.test.tsx` ; `e2e/public-shop.spec.ts` (service worker) |
| Coché, signalé, accessible | `shop/ShopRetired.test.tsx` (nom, description, axe) |
| Compte dans les 5, retirer puis recocher, échec d'envoi | `ShopRetired.test.tsx` |
| Retiré et enregistré : plus proposé, référentiel à jour ou en retard | `ShopRetired.test.tsx` |
| `trade_details` jamais envoyé | `ShopRetired.test.tsx` (corps du PATCH) ; `e2e/shop.spec.ts` |
| Quartier et commune désactivés | `ShopRetired.test.tsx` |
| Parcours à 360 px, clair et sombre | `e2e/shop.spec.ts` (débordement, axe, PATCH) |

## 3. Échec initial (ROUGE)
```
vitest run ShopRetired.test.tsx DeactivatedTrade.test.tsx   (avant le code)
Test Files  2 failed (2)
     Tests  16 failed | 9 passed (25)
Unable to find an accessible element with the role "checkbox" and name "Broderie (désactivé)"
expected [ 'Couture et stylisme' ] to deeply equal [ 'Couture et stylisme', 'Broderie' ]
expected [ 'Couture et stylisme', 'broderie' ] to deeply equal [ 'Couture et stylisme', 'Broderie' ]
expected undefined to deeply equal [ { code: 'couture', …(1) }, …(1) ]
```
Les 9 verts dès l'écriture décrivent le repli et l'existant. Prouvés par mutation de `formChoices.ts` ou
`formModel.ts` : retrait enregistré (commune, métier avec référentiel en retard), recochage pendant l'envoi,
`trade_details` glissé dans le PATCH. Le cas « référentiel en retard » a été ajouté après le `feat`, la mutation
correspondante ne faisant d'abord échouer aucun test.

## 4. Résultats (Node 22, conteneur `be062a-node`)
| Vérification | Résultat |
|---|---|
| `vitest run --coverage` | 79 fichiers, 1515 tests verts ; 99,24 % des lignes. `formChoices.ts` 98,5 %, `ShopForm`, `ShopEditPage`, `publicShop.ts` 100 % |
| `npm run lint`, `tsc --noEmit` | sans erreur |
| `npm run build` | sans erreur ; JS et CSS initiaux 118 Ko gzip |
| Client généré | identique à une régénération depuis `openapi/schema.yml` |
| Playwright (toute la suite) | 261 verts |

`client.test.ts:921` (instabilité signalée par la QA) n'a pas échoué.

## 5. Points d'attention
- **Commune et quartier : leur état est déduit.** La vitrine ne le donne pas ; « désactivé » signifie « absent du
  référentiel chargé », gardé jusqu'à une heure. Un quartier désactivé depuis moins d'une heure n'est donc pas
  signalé, et le professionnel peut le remplacer sans avertissement. Un lieu tout juste réactivé peut être signalé à
  tort. Pour l'éviter, il faudrait un `is_active` sur `quartier` et `commune` (tâche backend, non demandée ici).
- Sous une commune désactivée, le quartier détenu est signalé aussi, même s'il n'a pas été désactivé lui-même.
- Le formulaire de création ne reçoit pas de choix détenus : il n'y en a pas à l'ouverture.
- Avec une API sans `trade_details`, un métier détenu absent du référentiel est montré dans le formulaire sous son
  code, sans mention : il reste décochable.
- Déployer l'API avant le front. La consigne « ne désactiver aucun métier » (BE-062) vaut jusqu'à ce déploiement.

## 6. Non vérifié
- Pas d'essai contre l'API réelle : réponses simulées (MSW, `page.route`).
- Captures 360 px relues pour le métier désactivé seulement, pas pour la commune et le quartier désactivés (tests
  de composant et axe, sans rendu en navigateur).
- Pas de lecteur d'écran, de Lighthouse ni d'appareil réel.

## 7. Commits
Voir `git log origin/main..feat/BE-062-a-metier-desactive-visible`.
