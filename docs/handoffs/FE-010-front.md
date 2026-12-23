# FE-010 : alignement du front sur les maquettes

Statut : PRÊT POUR QA. Branche `feat/FE-010-maquettes` (issue de `feat/FE-009-cartes-fidelite`, 32f08c4). Commits locaux seulement.

Références : images de la maquette et, pour les valeurs exactes, le code source fourni par l'utilisateur (`conakry-market-connect`, lu seulement). Image contre code : l'image fait foi.

## Écrans

| Écran | Route | Démonstration (dev, `build:demo`) | Production |
|---|---|---|---|
| Coque | toutes | en-tête sur surface, motif sur l'accueil, navigation Accueil / Mes cartes / Vitrine (+ Composants), thème, pied de page « démonstration » | ni « Composants » ni pied de page |
| Accueil | `/` | héros, recherche, quartier, panneau, six métiers, artisans, annonces | titre, métiers, quartier, « Près de chez moi » |
| Vitrine | `/shops/:id` | fiche à motif, badges, réalisations, annonces, avis ; `/shops/demo-<nom>` sans appel à l'API | fiche à motif avec les seules données de l'API |
| Vitrines | `/vitrines` | - | cible de « Vitrine » hors session |
| Cartes | `/cartes`, `/cartes/:id` | deux cartes, QR, validité, tampon d'essai | « bientôt disponibles » |
| Guide de style | `/style` | clair et sombre côte à côte | absent |

Thème : celui du système, sauf choix gardé sur l'appareil (`boutik224.theme`, pas une donnée personnelle). `public/theme.js` le pose avant le premier affichage (script externe, compatible `script-src 'self'`).

Entrée « Vitrine » : en démonstration, la vitrine d'exemple ; en production, `/vitrine` avec session, sinon `/vitrines` (explication et « Se connecter »). Profil : pictogramme discret dans l'en-tête.

Aucun endpoint ajouté. `npm run api:check` : aucun écart. Aucune dépendance ajoutée.

## Preuves rouges (avant le code)

| Lot | Commit de test | Échec observé |
|---|---|---|
| Coque et thème | 2342281 | 27 échecs / 74 réussites (tests ciblés), thème 5/5 en échec |
| Accueil | dc56cbc | tests de l'accueil et des cartes d'artisan en échec (nombre non relevé) |
| Vitrine | 5f5b735 | `8 failed, 125 passed (133)` |
| Cartes | 40c2153 | `3 failed, 9 passed` ; `CardsPage.test.tsx` ne se chargeait pas (`resetDemoCards` absent) |
| Style | 234d299 | `7 failed (7)` |

Pas en test d'abord : les alignements visuels faits après comparaison (motif, pictogrammes, dimensions, débordement de l'en-tête, nombre d'artisans) ; le test du lien d'évitement est arrivé avec son code ; les parcours Playwright ont été mis à jour après les écrans.

## Résultats

- `npm test` : 52 fichiers, 1003 tests verts. Des avertissements `act(...)` s'affichent dans stderr.
- Couverture (`test:cov`) : 99,01 % des lignes, 93,96 % des branches (mesurée avant le dernier commit, qui ne change que l'accueil de démonstration et un seuil CSS).
- `npm run lint`, `npm run typecheck`, `npm run build` : sans erreur.
- Bundle initial : 108,6 Ko gzip (JS + CSS), limite 200 Ko.
- `npx playwright test` : 127 verts (Chromium, API simulée).
- Production : ni « démonstration » ni noms d'exemple dans `dist/`.

## Tests anciens modifiés (maquette)

- Motif : le contraste 3:1 entre ses formes n'est plus exigé ; motif attendu sur la photo de vitrine.
- Accueil : un seul choix « Votre quartier » ; six métiers puis « Tous les métiers », aussi sur grand écran ; la première action sans défiler est « Rechercher » en démonstration.
- Cartes : toutes en entier. « Voir la carte » et les lignes compactes n'existent plus ; le nom ouvre le détail. Les tests « action au-dessus de la navigation » sont remplacés par « le tampon d'essai s'atteint et le message est entier ». Tampons vides numérotés, sans cadeau.
- Style : plus de bascule propre à la page.
- Aides Playwright : la navigation « qui cache » est seulement celle collée en bas ; les formes internes des SVG ne comptent plus comme débordement.

## Écarts avec la maquette

1. QR code non inversé en sombre (`--qr-fg` sur `--qr-bg`) : un code inversé se lit mal. Son contenu n'est pas défini par le backend : valeur d'exemple.
2. Pictogramme « Profil » ajouté dans l'en-tête ; masqué libellé du thème sous 340 px.
3. « Tous les métiers (20) » sous les six tuiles.
4. Chevron après le nom d'une carte (ouvre le détail).
5. « Charger plus » sous les annonces (7 annonces d'exemple, 6 affichées).
6. Vitrine réelle : « Partager », état ouvert ou fermé, téléphone, semaine et itinéraire conservés.
7. Numéros au format fictif `6XX` au lieu de « 612 34 56 78 ».
8. Guide de style : exemples supplémentaires gardés ; libellés distincts pour les champs en erreur.
9. Un bouton peut désormais se passer de pictogramme (revient sur la règle FE-006).
10. Défauts non repris : « common.neuf », restauration chez la couturière, bouton soleil invisible, thème à moitié appliqué, tuiles « Restauration » collées aux bords.
11. Désaccord entre images : quatre artisans (clair) ou cinq (sombre et code) ; cinq retenus.

## À décider

- « Madina, Dixinn » : repris de la maquette, alors que Madina est à Matam. Filtrer par la commune Dixinn ne montre donc pas ces artisans.
- Garder ou non le chevron, le bouton « Tous les métiers », la place du profil.

## Demandes au backend

Sans ces API, les écrans restent en démonstration : recherche et annonces, notes et avis, badges, réalisations, cartes de fidélité (tampons, récompense, validité, contenu du QR code).

## Non vérifié

Firefox et Safari, appareils réels, lecteur d'écran à la main, Lighthouse, en-tête CSP réel, Node 22 (exécuté avec 21.0.0), backend réel. Pas de revue par un agent de relecture.
