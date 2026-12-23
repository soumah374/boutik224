# Rapport QA FE-010 – front

**Date :** 2026-12-23
**Commit examiné :** `beea447` (base `32f08c4`, `feat/FE-009-cartes-fidelite`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 9

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté | Rejeu QA du commit de test (suite complète) |
|---|---|---|---|---|
| Coque et thème | 2342281 | 609b417 | oui | 27 échecs / 953 réussites |
| Accueil | dc56cbc | 68af773 | oui | 33 échecs / 956 réussites |
| Vitrine | 5f5b735 | eeb2bc7 | oui | 8 échecs / 992 réussites |
| Cartes | 40c2153 | b709ab9 | oui | 3 échecs / 969 réussites (et un fichier non chargé) |
| Guide de style | 234d299 | 147572c | oui | 7 échecs / 996 réussites |
| Retouches visuelles, parcours Playwright | – | ca42a2d, 114df0b | non (déclaré) | – |

Preuve d'échec initiale présente et cohérente : oui, après rejeu. Le handoff ne donne que des comptes, sans sortie collée (voir MINEUR 7).

Jugement sur le TDD partiel : **acceptable**. Les comportements sont testés d'abord ; ce qui ne l'est pas relève de l'ajustement visuel, couvert après coup par Playwright.

Tests modifiés ou supprimés, comparés à la base : aucun affaiblissement d'une règle métier.
- Supprimés avec leur fonction : « Voir la carte » (focus), « grand écran : tous les métiers », bascule propre à `/style`, contraste 3:1 entre les formes du motif (décor seul).
- Des assertions ont été ajustées dans les commits `feat` (libellés, `option` devenue `group`, nombre de motifs passé à 0 puis revenu à 1, quatre puis cinq artisans). L'état final est équivalent ou plus strict.
- Playwright : « action visible sans défiler » est remplacé, pour les cartes, par un contrôle plus faible (MINEUR 8).
- Aucun `skip`, `only` ni `fixme`.

## 2. Résultats automatiques (Node 21.0.0)

| Vérification | Commande | Résultat |
|---|---|---|
| Tests | `npm test` | 52 fichiers, 1003 tests verts, avertissements `act(...)` dans stderr |
| Couverture | `npm run test:cov` | lignes 98,98 %, branches 93,89 %, fonctions 96,92 % |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Build | `npm run build` | sans erreur |
| Contrat | `npm run api:check` | aucun écart |
| Bundle initial | sortie du build | JS 105,86 + CSS 3,24 = 109,1 Ko gzip, hors fragments de la page |
| Playwright | `npx playwright test` | 127 verts |
| Audit | `npm audit --audit-level=high` | 12 vulnérabilités (2 hautes, 2 critiques) ; `--omit=dev` : 1 modérée. `package.json` et le verrou sont inchangés |
| Lighthouse | – | non exécuté (absent) |
| Backend | – | hors périmètre |

Contrôles QA supplémentaires, sur les builds de production et de démonstration :
- axe, débordement, cibles de 48 px, chevauchement dans l'en-tête : 320, 360, 768 et 1280 px, clair et sombre. Seule alerte : `target-size` sur le sélecteur de quartier à 320 px, quand la navigation collée le recouvre avant défilement (faux positif).
- CSP `default-src 'self'; script-src 'self'; style-src 'self'` posée par interception : aucune violation.
- Thème : attribut posé avant `DOMContentLoaded` après rechargement, choix conservé malgré le réglage système, réglage système suivi sans choix.
- Clés i18n : 327 clés littérales vérifiées, aucune manquante.
- Couleurs en dur hors `tokens.css` : aucune. Aucun appel externe ajouté.
- `dist/` : aucun nom d'exemple ; `/shops/demo-*` affiche « Vitrine introuvable » ; `/style` renvoie à l'accueil ; aucun lien vers eux.
- Hors ligne avec service worker : `/`, `/cartes`, `/vitrines` s'ouvrent.
- « Vitrine » : visiteur vers `/vitrines` puis connexion (`from: /vitrine`) ; session valide vers `/vitrine` ; session périmée vers la connexion avec message.

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---|---|---|
| Coque, navigation, pied de page de démonstration seul | `AppShell.test.tsx` | oui |
| Thème mémorisé, sans éclair, compatible CSP | `theme.test.tsx`, `e2e/theme.spec.ts` | oui |
| Accueil de la maquette, tous les métiers accessibles | `HomePage.test.tsx`, `e2e/home.spec.ts` | oui |
| Vitrine et vitrines d'exemple | `PublicShopPage.test.tsx`, `e2e/public-shop.spec.ts` | oui |
| Cartes, QR sombre sur clair, tampon d'essai | `CardsPage.test.tsx`, `tokens.test.ts`, `e2e/cards.spec.ts` | oui |
| Guide de style clair et sombre | `StylePage.test.tsx`, `e2e/style.spec.ts` | oui |
| Aucune donnée fictive en production | `e2e/home.spec.ts` | oui |
| « Vitrine » sans impasse | `AppShell.test.tsx` | oui |

## 4. Problèmes

### [MAJEUR 1] Les boutons en cours de chargement sont grisés et peu lisibles
- **Où :** `frontend/src/components/ui/Button.module.css:22-30` (avec `Button.tsx:43`)
- **Observé :** le style désactivé vise désormais aussi `[aria-disabled='true']`, posé pendant `loading`. « Envoi en cours… », « Connexion… », « Enregistrement… » passent de la couleur pleine (base) à un gris à 72 % d'opacité : contraste calculé 2,92:1 en clair, 4,65:1 en sombre.
- **Attendu :** le libellé d'attente reste lisible (4,5:1), surtout en plein soleil. WCAG exempte les composants inactifs et axe ne le signale donc pas, mais c'est une régression sur un message d'état.
- **Reproduire :** `/style`, bouton « Chargement… » ; ou envoyer le numéro sur `/connexion` avec un réseau lent.
- **Correction :** exclure `[aria-busy='true']` de la règle, ou retirer l'opacité.

### [MINEUR 1] « Charger plus » des annonces perd le focus
- **Où :** `frontend/src/demo/HomeDemo.tsx:159-168`
- **Observé :** au clavier, le bouton disparaît et le focus tombe sur `body` ; la tabulation suivante saute à la navigation. Démonstration seulement ; la base avait déjà ce défaut.
- **Attendu :** focus sur la première annonce ajoutée, comme `CardList.tsx`.
- **Reproduire :** `/` en démonstration, focus sur « Charger plus », Entrée.

### [MINEUR 2] « Voir la vitrine » ne fait rien sur la vitrine elle-même
- **Où :** `frontend/src/demo/ShopDemo.tsx:91-97`, `demo/ListingItem.tsx:11`
- **Observé :** sous « Ses annonces », toucher une annonce mène à la page déjà ouverte, sans défilement ni retour visible.
- **Attendu :** pas de lien sur sa propre vitrine (la maquette le montre : choix de l'utilisateur).
- **Reproduire :** `/shops/demo-aissatou`, toucher « Robe sur mesure ».

### [MINEUR 3] Le thème n'est pas synchronisé entre onglets
- **Où :** `frontend/src/theme/theme.ts:14-18`
- **Observé :** changer le thème dans un onglet ne change pas l'autre avant rechargement.
- **Attendu :** écouter l'évènement `storage`.

### [MINEUR 4] « Retour » et « Tous les métiers » en retrait
- **Où :** `features/shop-public/ShopLayout.tsx:15-22`, `features/home/TradeGrid.tsx:97-105`
- **Observé :** le remplissage du bouton décale le texte d'environ 22 px par rapport au bord du contenu (maquette : « Retour » aligné).

### [MINEUR 5] Textes de démonstration dans le paquet de production
- **Où :** `frontend/src/i18n/fr.json` (`nav.components`, `publicShop.fictitious*`)
- **Observé :** présents dans `dist/assets/index-*.js`, jamais affichés.
- **Attendu :** les ranger dans les fichiers de `demo/`.

### [MINEUR 6] Retour à l'accueil : la position n'est pas toujours retrouvée
- **Où :** `frontend/src/demo/HomeDemo.tsx` (parcours accueil, vitrine, retour)
- **Observé :** parti d'une annonce à `scrollY` 4209, « Retour » ramène à 1629 (contenu chargé en différé). Démonstration seulement.

### [MINEUR 7] Handoff : preuves d'échec résumées
- **Où :** `docs/handoffs/FE-010-front.md:25-35`
- **Observé :** comptes seulement, « nombre non relevé » pour l'accueil (33 au rejeu).

### [MINEUR 8] Parcours des cartes : contrôle annoncé non fait
- **Où :** `frontend/e2e/cards.spec.ts:94-108`
- **Observé :** « le tampon d'essai s'atteint sans rien recouvrir » ne vérifie aucun recouvrement du bouton.

### [MINEUR 9] Avertissements `act(...)` dans les tests
- **Où :** `AppShell.test.tsx`, `theme.test.tsx`, entre autres.

## Choix à faire par l'utilisateur
1. « Madina, Dixinn » (`demo/artisans.ts`, fiches Aissatou et Fatoumata) : contredit le référentiel, où Madina est à Matam. Filtrer sur Dixinn ne montre rien.
2. Une fois le thème touché, rien ne permet de revenir au réglage du téléphone.
3. En production, « Vitrine » mène un client connecté à « Seuls les comptes professionnels… ». Elle est aussi active sur la vitrine d'un autre commerçant, alors qu'elle mène ailleurs.
4. Les tracés du logo, du motif et des pictogrammes sont repris à l'identique de `conakry-market-connect` (aucun fichier de licence). La consigne disait « pas de code Lovable » : confirmer que ces dessins sont bien les vôtres à réutiliser.
5. Ajouts hors maquette à garder ou non : chevron des cartes, « Tous les métiers (20) », pictogramme Profil.

## Non vérifié
Firefox, Safari, appareils réels, lecteur d'écran, Lighthouse, en-tête CSP du serveur réel, Node 22, backend réel (le serveur du port 8000 ne sert pas `/api/v1/ref/`, les réponses ont été simulées), `stryker`.

## 5. Tâches de suivi proposées
- Corriger le MAJEUR 1 (test d'abord), puis les MINEUR 1 à 4.
- Mettre à jour les dépendances signalées par `npm audit` (préexistant).
- Lighthouse mobile avant mise en ligne.
