# Handoff FE-020 – Description de la vitrine (écrans)

**Branche :** la même que BE-020-b : `frontend-ci-ok` exige un client à jour avec le schéma. · **Statut :** QA APPROUVÉE

## Écrans
| Écran | Ajout | États |
|---|---|---|
| `/vitrine/creer`, `/vitrine/modifier` (professionnel) ; action principale inchangée | champ « Description » (`TextArea`, nouveau composant) | limite annoncée ; trop long : « retirez-en 3 », texte gardé, focus ; erreur du serveur sous le champ |
| `/vitrine` | texte sous le statut | vide : « Non renseigné : description » |
| `/shops/:id` (public) | texte sous le nom | vide : rien ; hors ligne : copie locale |

Données : `description` de `GET /shops/mine/` et `GET /shops/{id}/`, bornée à 500 caractères par `sanitize`. Longueur comptée en points de code, comme le serveur.

## Preuve rouge
04ea52a : 11 échecs, 242 réussites avec le filtre `src/features/shop*`, `shop-photos` compris (`publicShop`, `PublicShopPage`, `ShopCreatePage`, `ShopDesign`, `ShopEditPage`). « sans description » passait déjà. Les parcours Playwright ont été ajoutés après le code.

## À savoir
- `src/api/client.test.ts` (« 401 arrivé après l'échec du refresh ») échoue par moments sur une machine chargée ; fichier et client identiques à `main`.

## Résultats
`npm run test:cov` 1265 verts (99,1 % des lignes, 92,42 % des branches) ; `npx playwright test` 222 verts ; `lint`, `typecheck`, `api:check` sans erreur ; JS initial 112 Ko gzip. Exécuté sous Node 21.
