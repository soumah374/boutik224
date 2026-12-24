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

---

## Seconde revue

**Date :** 2026-12-23
**Commit examiné :** `31e3406` (base `5862287`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 (préexistant) · MINEUR : 3

### Réserves de la première revue

| Réserve | État | Vérification |
|---|---|---|
| MAJEUR 1, bouton en chargement | levée | Contraste mesuré à 4,5:1 au moins dans les deux thèmes (`e2e/style.spec.ts`) |
| MINEUR 1, focus après « Charger plus » | levée | Au clavier, focus sur « Réparation des freins » |
| MINEUR 2, « Voir la vitrine » sur sa propre page | levée | Aucun lien dans « Ses annonces » |
| MINEUR 3, thème entre onglets | **partielle** | Voir MINEUR N1 |
| MINEUR 4, retraits | levée | `e2e` « s'aligne », capture de l'anneau de focus |
| MINEUR 5, textes de démonstration | levée | Aucune occurrence dans `dist/` |
| MINEUR 6, position au retour | levée | Parti de 1641 et 4219, revenu à 1641 et 4219 |
| MINEUR 7, sorties rouges | levée | Rejeu collé dans le handoff, annoncé comme tel |
| MINEUR 8, recouvrement | levée | Contrôle présent et vert |
| MINEUR 9, `act(...)` | levée | 0 avertissement sur toutes les passes. Le garde retiré ne laisse aucune trace ; rien n'empêche un retour |

### Décisions de l'utilisateur

| Critère | Test | OK |
|---|---|---|
| « Madina, Matam », filtre Matam | `artisans.test.ts`, `HomePage.test.tsx` | oui |
| Automatique, Clair, Sombre | `theme.test.tsx` | oui, pour un utilisateur connecté (voir choix 1) |
| « Vitrine » selon le rôle, inactive chez un autre | `AppShell.test.tsx` | oui (voir N2 et N3) |
| Chevron, « Tous les métiers (20) », icône Profil | tests existants | oui |
| Licence Lucide | `licences.test.ts` ; identique à `lucide-react/LICENSE`, présente dans `dist/licences/` | oui |

Parcours « Vitrine » sur le build de production, après rechargement :

| Cas | Résultat |
|---|---|
| Professionnel, `/me` en 3 s | `/vitrines` affichée, puis `/vitrine` ; Retour vers `/` ; aucune boucle |
| Professionnel, `/me` en erreur 500 | reste sur `/vitrines` avec « Ma vitrine » ; pas d'impasse |
| Client | `/vitrines`, sans redirection |
| Session périmée | `/vitrines` avec « Se connecter » ; aucun appel à `/me` |
| Visiteur | `/vitrines`, aucun appel d'API hors référentiels |
| Lien direct `/vitrines` (professionnel) | `/vitrine` ; Retour vers la page précédente |

### Tests modifiés avec le code
Aucune règle affaiblie. Les deux changements de `92dd2e2` suivent la conception (rôle non demandé par la coquille ; libellé contenant « téléphone »). Les commits de test rejoués échouent bien : 3, 1, 1, 1 et 14 échecs.

### Résultats réels (Node 21.0.0)

| Vérification | Résultat |
|---|---|
| `npm test`, machine au repos | 1029 verts sur 7 passes, 0 avertissement `act` |
| Couverture | lignes 99 %, branches 94,13 %, fonctions 96,96 % |
| `lint`, `typecheck`, `build`, `api:check` | sans erreur ni écart |
| Playwright | 134 verts |
| Bundle initial | JS 109,69 + CSS 3,25 Ko gzip (+3,8 Ko) |
| axe, débordement, 48 px, 320 à 1280 px, deux thèmes | seul le faux positif `target-size` à 320 px déjà décrit |

Sous forte charge (9 suites en parallèle), des tests échouent par dépassement du délai de 1 s (1 à 3 par suite). La base `5862287` fait de même (2 à 5) : fragilité préexistante, à suivre.

### Nouvelles réserves

#### [MAJEUR, préexistant] Après une session expirée, le compte suivant voit les données du précédent
- **Où :** `frontend/src/api/client.ts` (`endSession`), `features/auth/authApi.ts` (`useVerifyOtp`) : le cache des requêtes n'est vidé qu'à la déconnexion volontaire et à la suppression du compte.
- **Observé :** le compte A (professionnel) expire, B (client) se connecte dans le même onglet moins de 30 s après la dernière lecture : B voit le nom, le numéro masqué, le rôle et la vitrine de A. L'entrée « Vitrine » suit le rôle de A. Avec un cache plus ancien, les données sont relues.
- **Attendu :** cache vidé à la fin de session et à la connexion.
- **Préexistant :** reproduit à l'identique sur `32f08c4` pour le profil. FE-010 ne l'introduit pas, d'où l'absence d'effet sur le verdict. À corriger avant toute mise en production (téléphones partagés).
- **Reproduire :** `/profil` avec A ; faire répondre 401 à l'API et au rafraîchissement ; « Enregistrer » ; se connecter avec B.

#### [MINEUR N1] La synchronisation entre onglets cesse après un passage par le profil
- **Où :** `frontend/src/theme/theme.ts:32-41`
- **Observé :** chaque abonné ajoute la même fonction `follow` ; le navigateur ne l'enregistre qu'une fois. Quand « Apparence » est démontée, `removeEventListener` la retire aussi pour le bouton de l'en-tête. Vérifié : un autre onglet passe en clair, celui-ci reste sombre.
- **Attendu :** l'écoute reste tant qu'un abonné existe (fonction propre à chaque abonnement, ou écoute unique).
- **Reproduire :** deux onglets ; dans le premier, Profil puis Accueil ; changer le thème dans le second.

#### [MINEUR N2] Le professionnel voit brièvement la page publique avant sa vitrine
- **Où :** `frontend/src/features/shop/VitrinesPage.tsx:20-24`
- **Observé :** après rechargement, `/vitrines` s'affiche entière le temps de lire le rôle, puis change seule. Sur réseau lent, plusieurs secondes.
- **Attendu :** un squelette tant que la lecture est en cours, le contenu actuel en cas d'échec ou hors ligne.

#### [MINEUR N3] Un « Retour » sans effet si « Ma vitrine » est touché avant l'arrivée du rôle
- **Où :** `frontend/src/features/shop/VitrinesPage.tsx:40-44`
- **Observé :** historique `/`, `/vitrines`, `/vitrine` ; le premier Retour repasse par `/vitrines`, qui renvoie à `/vitrine` ; le second sort. Pas de boucle.
- **Attendu :** `replace` sur ce lien.

### Captures du développeur
Rejouées depuis `31e3406` avec ses scripts : identiques au pixel. Sur `vitrine-*-1280.png`, la barre « Appeler / WhatsApp » recouvre le pied de page : artefact de la capture pleine page. En usage réel, défilé en bas, le pied de page reste au-dessus. `e2e.log`, dans le même dossier, est ancien (08:24).

### Choix restants pour l'utilisateur
1. « Automatique » n'est accessible que dans le profil, donc avec un compte : un visiteur qui a touché le bouton de thème ne peut plus revenir au réglage du téléphone.
2. Corriger la fuite entre comptes avant la fusion, ou dans une tâche séparée.

### Non vérifié
Firefox, Safari, appareils réels, lecteur d'écran, Lighthouse, CSP du serveur réel, Node 22, backend réel (réponses simulées), `stryker`, `npm audit` (dépendances inchangées, non relancé).

---

## Troisième revue : seconde reprise de la vitrine

**Date :** 2026-12-23
**Commit examiné :** `de2b4df` (base `3d90bcd`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

### Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté | Rejeu QA sur `076f536` |
|---|---|---|---|---|
| « Voir la vitrine » ramène à la fiche | 076f536 | 5811fb5 | oui | 1 échec, 1049 réussites |
| En-tête, hauteur des annonces | 076f536 | 5811fb5 | oui | échec (`x : 450 au lieu de 475`) |
| Pastilles de 64 px | 076f536 | 5811fb5 | oui | échec (66 au lieu de 64) |

Playwright au rejeu : 2 échecs, 4 réussites. Aucun test modifié entre `076f536` et `de2b4df`, aucun `skip`. Le handoff ne donne que des comptes d'échecs, qui concordent.

Mutations (tests `shop-public`, `components/ui`, `home` : 308) :

| Règle cassée | Résultat |
|---|---|
| Focus sur `#contenu` retiré | 1 échec |
| Retour en haut retiré | 6 échecs |
| Garde des clics modifiés retirée | **aucun échec** |
| `preventDefault` retiré | **aucun échec** |

### Résultats automatiques (Node 21.0.0)

| Vérification | Commande | Résultat |
|---|---|---|
| Tests | `npm test` | 56 fichiers, 1050 verts |
| Couverture | `npm run test:cov` | 1050 verts ; lignes 99,05 %, branches 94,17 %, fonctions 97,04 % ; 0 avertissement `act` |
| Lint, format, typage | `lint`, `typecheck` | sans erreur |
| Contrat | `npm run api:check` | aucun écart |
| Build | `npm run build` | réussi ; bundle initial 109,96 (JS) + 3,31 (CSS) Ko gzip |
| Playwright | `npx playwright test` | 143 verts (le handoff ne donne pas de total pour cette reprise) |
| Audit | `npm audit --audit-level=high` | 12 vulnérabilités (2 hautes, 2 critiques) ; `--omit=dev` : 1 modérée ; dépendances inchangées par ces commits |

Une première passe de `test:cov` a donné 19 échecs par dépassement de délai, pendant des mises en veille de la machine (charge jusqu'à 289). La relance, avec la même révision, est verte.

### Contrôles navigateur (Chromium)

- En-tête et vitrine à 320, 360, 768, 1279, 1280 et 1440 px, clair et sombre, police de 16 px : ni chevauchement, ni débordement, ni cible sous 48 px dans l'en-tête, aucune violation axe.
- Clavier, 360 et 1280 px : Entrée sur une annonce ramène en haut, focus sur `#contenu`, tabulation suivante sur « Retour », historique inchangé. Un clic sur le mot « Voir la vitrine » fait de même.
- Cmd+clic, Maj+clic et clic du milieu ouvrent un nouvel onglet sans faire défiler la page d'origine. Ctrl+clic n'ouvre rien sous macOS (comportement attendu du système) ; non vérifié sous Windows ou Linux.
- Accueil et `/style`, avant et après, à 360 et 1280 px : pastilles de 66 à 64 px et cartes d'annonce avec action plus hautes de 7 px, sans autre écart de hauteur d'article ni débordement.
- `dist/` : aucun nom ni texte d'exemple. Seul `demoShop` apparaît, comme nom de propriété.

### Couverture des critères

| Critère | Test | OK |
|---|---|---|
| « Voir la vitrine » présent et utile | `PublicShopPage.test.tsx` | oui (clic modifié non testé) |
| Navigation et thème aux cotes à 1280 px, profil conservé | `e2e/vitrine-maquette.spec.ts` | oui à 16 px (voir MAJEUR 1) |
| Annonces et avis aux cotes | `e2e/vitrine-maquette.spec.ts` | oui |
| Pastilles de 64 px | `e2e/vitrine-maquette.spec.ts` | oui |

### Problèmes

#### [MAJEUR 1] L'icône « Profil » sort de l'écran avec une police agrandie
- **Où :** `frontend/src/components/layout/AppShell.module.css:108-118`
- **Observé :** le seuil est en px (1280) alors que la largeur de la rangée est en rem (`max-width: 75rem`). Avec une police de 18 px ou plus, la rangée occupe tout l'écran et l'icône placée à sa droite dépasse : défilement horizontal de toute la page et pictogramme coupé. À 1280 px : 21, 18 et 12 px de trop pour 18, 20 et 24 px ; à 1366 px : 13, 18 et 12 px ; à 1440 px : 18 et 12 px pour 20 et 24 px. Vu sur la vitrine et l'accueil.
- **Attendu :** aucun débordement. C'est une régression : `3d90bcd` ne déborde pas dans les mêmes conditions.
- **Reproduire :** Chrome, Réglages, Apparence, taille de police « Grande », fenêtre de 1280 px, `/shops/demo-aissatou`.
- **Piste (non essayée) :** exprimer le seuil en rem (`min-width: 80rem`), ou ne sortir l'icône que si la marge disponible suffit. Ajouter le test d'abord.

#### [MAJEUR 2] Le clic modifié n'a aucun test
- **Où :** `frontend/src/components/ui/ListingCard.tsx:46-51`
- **Observé :** retirer la garde `metaKey`, `ctrlKey`, `shiftKey`, `altKey` laisse les tests verts. Le comportement est correct aujourd'hui (vérifié à la main) mais rien ne le protège.
- **Attendu :** un test du clic modifié (`defaultPrevented` faux, fiche non remontée).

#### [MINEUR 1] Handoff en partie périmé
- **Où :** `docs/handoffs/FE-010-front.md:220`
- **Observé :** « Écarts avec la maquette », point 13, dit encore que « Voir la vitrine » est retiré. La section de la seconde reprise ne donne pas les résultats finaux des commandes.

#### [MINEUR 2] Aucun repère visible sur la cible du focus
- **Où :** `frontend/src/demo/ShopDemo.tsx:31-34` avec `AppShell.module.css` (`.content:focus { outline: none }`)
- **Observé :** après Entrée, le focus est sur un bloc sans nom ni contour. La page remonte et la tabulation suivante montre « Retour ».
- **Attendu :** de préférence, focus sur le nom de l'artisan (`h1`). Non essayé avec un lecteur d'écran.

#### [MINEUR 3] Une partie du test d'en-tête n'a pas été vue en échec
- **Où :** `frontend/e2e/vitrine-maquette.spec.ts:156-177`
- **Observé :** au rejeu, le test s'arrête au premier écart (navigation) ; les cotes des annonces, de « Voir la vitrine » et du titre des avis ne sont pas vues en échec. De même, aucun test ne détecte le retrait de `preventDefault` (`ListingCard.tsx:48`).

### Écarts volontaires (pour l'utilisateur)

Icône « Profil » conservée et « Madina, Matam » au lieu de Dixinn : constatés, conformes à ce qui a été annoncé. Sous 1280 px, le bouton de thème reste décalé par rapport à la maquette.

### Non vérifié

Firefox, Safari, Windows, appareils réels, lecteur d'écran, Lighthouse (PWA : seuls des styles et un composant de démonstration ont changé), CSP du serveur réel, Node 22, backend réel, `stryker`. La vitrine alimentée par l'API n'a été contrôlée que par les tests commités. Comparaison à la maquette faite à l'œil et par les cotes des tests, pas au pixel.

---

## Contre-revue des corrections (`856ad60..301a47f`)

**Date :** 2026-12-23
**Commit examiné :** `301a47f`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 (antérieur à ces corrections) · MINEUR : 2

### Réserves de la troisième revue

| Réserve | État | Vérification |
|---|---|---|
| MAJEUR 1, icône « Profil » hors écran (grand écran) | levée de 12 à 24 px de police | Aucun débordement de 1279 à 1936 px, dont 1366 et 1440, polices 16, 18, 20, 24, juste sous et au seuil (80rem). Voir MINEUR C1 à 9 px |
| MAJEUR 2, clic modifié sans test | levée | Retirer chacune des quatre gardes fait échouer au moins un test |
| MINEUR 1, handoff périmé | levée | Point 13 et résultats à jour |
| MINEUR 3, `preventDefault` et cotes non vus en échec | levée | Retrait de `preventDefault` : 1 échec ; retrait de la marge de l'action : `bottom : 1414 au lieu de 1422` |
| MINEUR 2, focus sans contour | reste | Non traité, noté dans le handoff |

À 1280 px et 16 px, les positions de l'en-tête sont identiques à celles de `de2b4df`, dans les deux thèmes.

TDD : `b003715` précède `61b7256`. Au rejeu de `b003715`, `vitrine-maquette.spec.ts` donne 4 échecs (21, 18, 12 et 19 px d'excès) et 7 réussites, comme annoncé. Les tests du clic modifié portent sur du code déjà écrit, ce que le handoff dit ; ils ont été validés par mutation.

### Résultats (Node 21.0.0)

`npm test` : 56 fichiers, 1055 verts, 0 avertissement `act` · `lint`, `typecheck`, `build` : sans erreur (bundle initial 109,95 + 3,32 Ko gzip) · `npx playwright test` : 148 verts.

### Problèmes restants

#### [MAJEUR, antérieur à ces corrections] En-tête trop large à petite largeur avec une grande police
- **Où :** `frontend/src/components/layout/AppShell.module.css` (`.sign`, `.tools`), rangée sans retour à la ligne
- **Observé :** police de 20 px : 29 px de trop à 360 px, 83 px à 768 px. Police de 24 px : 35 px à 320 px, 91 px à 360 px, 237 px à 768 px. Police de 18 px : 6 px à 768 px. « Profil » ou les outils sortent de l'écran. Mêmes valeurs sur `3d90bcd`, donc ces corrections n'en sont pas la cause ; `32f08c4` (avant FE-010) ne déborde pas. La troisième revue ne l'avait pas mesuré.
- **Attendu :** aucun défilement horizontal.
- **Reproduire :** Chrome, taille de police « Très grande », fenêtre de 360 px, `/`.

#### [MINEUR C1] Débordement de 12 px au plus avec une police de 9 px
- **Où :** `AppShell.module.css:110`
- **Observé :** à 9 px de police (« Très petite »), entre 720 et 743 px de large, « Profil » dépasse de 12 px au plus et recouvre le bouton de thème. `3d90bcd` ne déborde pas : le seuil vaut alors 720 px et la cible de 48 px, fixe, ne tient plus dans la marge.
- **Attendu :** aucun débordement. Piste non essayée : ajouter une condition `and (min-width: 768px)`.

#### [MINEUR 2, inchangé] Focus sans contour après « Voir la vitrine »
- **Où :** `frontend/src/demo/ShopDemo.tsx:31-34`

### Non vérifié

Firefox, Safari, Windows, barres de défilement classiques (le navigateur sans tête n'en réserve pas la place), zoom texte d'Android, appareils réels, lecteur d'écran.
