# Rapport QA FE-024 – front

**Date :** 2026-12-31
**Commit examiné :** 8da1776 (contre-vérification, voir la section 8)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3 (points encore ouverts)

Historique : première revue sur 7fd2525, APPROUVÉ avec 0 BLOQUANT, 2 MAJEUR, 6 MINEUR (sections 1 à 7). Les huit points sont corrigés en 8da1776. Les points ouverts ci-dessus sont nouveaux ou résiduels.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Écran, accès, période, indicateurs, états | 541ae7d, 4407e94 | 3bf495e | oui |
| Police à 200 % avec quatre rubriques | 14b6158 (e2e) | 3de8808 | oui |
| Parcours e2e du reste de l'écran | 14b6158, après 3bf495e | 3bf495e | complément des tests unitaires |
| Espace sous le menu (CSS seul) | aucun | 70d87fb | sans objet |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée. Sur l'arbre de 541ae7d, sans la ligne `beforeAll` : `Test Files 2 failed`, `Tests 30 failed | 1 passed (31)`, import `./figures` absent. La seule réussite est « autre compte : rien ».

Le test « hors ligne après une première lecture » (4407e94), jamais vu rouge seul, discrimine bien : il échoue quand on retire le message hors ligne (M09), quand on masque les chiffres lus (M10) et quand la période sort de la clé de cache (M15).

Tests modifiés après leur commit rouge : titre « Avis donnés », assertion « 0 % » rendue plus stricte, mise en forme. Aucun affaiblissement, aucun `skip`.

## 2. Résultats automatiques
Conteneur `fe024-node` (Node 22), worktree monté.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npx vitest run --coverage` | 1568 sur 1568, 81 fichiers ; lignes 99,27 %, branches 94,88 %, fonctions 97,82 % ; `features/admin` : lignes 100 %, branches 97,97 % |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Sécurité (audits) | `npm audit` | non lancé (appel externe exclu) ; aucune dépendance changée |
| Migrations | | sans objet |
| Contrat OpenAPI | `npm run api:generate`, comparaison | aucune différence |
| Bundle | `npm run build`, `gzip -9` sur les fichiers de `index.html` | 118 658 octets (JS 115 190, CSS 3 468), sous 200 Ko |
| Copie hors ligne | lecture de `dist/sw.js` | 49 entrées, aucun fichier d'administration |
| Lighthouse | | non lancé |
| Playwright | `npx playwright test --workers=3` | 274 sur 274 |

La revue de BE-067 lançait pendant ce temps un script de mutations (pytest sur cinq applications, pas la suite complète). Aucun échec par délai, aucune relance nécessaire.

### Mutations (copies dans le conteneur, worktree intact)
| # | Mutation | Résultat |
|---|---|---|
| M01, M02 | garde de rôle : tout compte ; modérateur admis | détectées |
| M03, M04 | entrée de navigation, carte du profil pour tous | détectées |
| M05, M06 | coût SMS inconnu (période, précédente) affiché comme un montant | détectées |
| M07, M08 | pourcentage depuis zéro ; vers un nombre négatif | détectées |
| M09, M10 | hors ligne : message retiré ; chiffres lus masqués | détectées |
| **M11** | hors ligne : squelette affiché sans fin | **survit** |
| M12, M13, M15 | période : URL ignorée ; toute valeur envoyée ; absente de la clé de cache | détectées |
| M14 | période empilée dans l'historique | survit sous Vitest, **détectée par Playwright** |
| M16 | 403 ignoré | détectée |
| **M17** | 403 ignoré quand des chiffres sont déjà lus | **survit** |
| M18, M19 | rétention `null` en « 0 % » ; aucun avis en « 0 sur 5 » | détectées |
| **M20** | « plateforme vide » sans regarder la période précédente | **survit** |
| M21, M22 | vitrines actives fausses ; net négatif non signalé | détectées |
| E2E | exclusion de la copie hors ligne retirée ; correctif de `BottomNav` retiré | détectées |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| 1. Route à la demande, client typé, hors bundle et copie hors ligne | bloc « période » ; e2e « le public ne télécharge rien » | oui (voir m3) |
| 2. Session, rôle `admin`, 403 sans boucle, aucun stockage | bloc « accès » ; e2e « compte non administrateur », « 403 » | oui (voir M2) |
| 3. 7, 30, 90 jours dans l'URL, dates, aujourd'hui signalé | bloc « période » ; e2e « du profil au tableau » | oui |
| 4. Indicateurs, valeur précédente, évolution | « chaque chiffre… » | oui |
| 5. Inconnus, zéro, net négatif, couleur, rétention | rétention, inconnus, net négatif ; `figures.test.ts` ; e2e couleur | oui (voir m1) |
| 6. Aide pro actif, rétention, encaissé | « une aide dit… » | oui |
| 7. États | bloc « états », 401, plateforme vide ; e2e « squelette » | oui |
| 8. 360 px, grand écran, thèmes, sémantique, police agrandie | axe ; e2e 360, 768, 1280 px, clair et sombre, 200 % | oui (voir M1) |

### Contrôles manuels
- **Chiffres** : aucun recalcul hors évolution. Coût `null` : « Coût inconnu » et fournisseurs, jamais 0. Aucun pourcentage depuis zéro ou autour d'un négatif. Définitions des pros actifs, de la rétention et de l'encaissé conformes à `docs/tasks/BE-066.md` et à `apps/shops/selectors.py`.
- **Accès** : sans session, connexion ; client, pro, ambassadeur, modérateur : « Réservé », aucun appel au tableau ; administrateur sans `is_staff` : « Accès refusé », un seul appel.
- **Captures regardées** : 360 px sombre, 1280 px clair, 360 px à 200 %. Rien de coupé ni d'illisible hors M1.
- **Clavier** (360 px, 100 et 200 %) : ordre logique, contour visible, aucun élément focalisé caché par la barre.
- **Noms accessibles** : deux `nav` nommés, quatre régions, titres de niveaux 1 à 4 sans saut.
- **`BottomNav`** : mesuré avec et sans les deux règles CSS, à 320 et 360 px, 100, 150 et 200 %. Client, pro et anonyme : mêmes hauteurs et toujours une rangée ; seul effet, à 320 px et 200 %, un chevauchement de 2 px disparaît. Administrateur à 200 % : chevauchement de 14 à 24 px avant, deux rangées après (195 px sur 740). Téléphone couché 640 × 360 : une rangée (122 px). Les débordements horizontaux à 200 % sur `/cartes` existent aussi sans le changement.
- **`hiddenByNav`** : pas trop permissif. Sur le tableau, l'ancienne version annonçait 47 px masqués à tort (texte d'aide replié), la nouvelle 0. Barre forcée en position fixe : la nouvelle détecte encore (33 px).

## 4. Problèmes

### [MAJEUR] M1 – Les montants sont coupés au milieu du nombre à police agrandie
- **Où :** `frontend/src/features/admin/Admin.module.css:95` (`.value`, `font-size: 1.75rem`)
- **Observé :** à 360 px et 200 %, « 1 250 000 000 GNF » s'affiche « 1 250 000 » puis « 000 GNF ». La première ligne se lit comme un montant mille fois plus petit. Coupure dès 9 chiffres à 360 px (100 000 000 GNF), dès 8 à 320 px ; à 320 px et 150 %, dès 10. Aucune coupure à 100 %, ni à 360 px et 150 %.
- **Attendu :** le nombre reste d'un seul tenant ; seul « GNF » peut passer à la ligne.
- **Gravité :** MAJEUR et non BLOQUANT : rien n'est perdu ni tronqué, écran interne, réglage extrême. Mais 100 millions de GNF sur 90 jours est un volume plausible, et la lecture peut être fausse.
- **Pourquoi les tests passent :** `brokenWords` (`e2e/helpers.ts`) ne regarde que `h1, h2, button, a, label` ; le test à 200 % ne vérifie que le débordement.
- **Reproduire :** `/administration` à 360 px avec `document.documentElement.style.fontSize = '200%'` et `revenue.collected = 1250000000`.
- **Piste :** borner la taille par la largeur (`font-size: min(1.75rem, …vw)`) et ajouter une assertion sur le nombre de lignes du nombre.

### [MAJEUR] M2 – Le retrait d'accès après une première lecture n'est pas testé
- **Où :** `frontend/src/features/admin/AdminDashboardPage.tsx:60-63` ; `AdminDashboardPage.test.tsx` (bloc « accès »)
- **Observé :** le commentaire annonce « un accès retiré ne les laisse pas à l'écran », mais limiter le 403 au cas sans données (`!data &&`) laisse les 44 tests verts (M17). Le code actuel est correct.
- **Attendu :** un test : première lecture réussie, nouvelle lecture en 403, plus aucun chiffre à l'écran.
- **Reproduire :** ajouter `!data &&` à la condition du 403, puis `npx vitest run src/features/admin`.

### [MINEUR] m1 – « Hausse de 0 % » pour une variation infime
- **Où :** `figures.ts:33`, `Metric.tsx:18`
- **Observé :** le pourcentage est arrondi à une décimale : 193 010 après 193 000 donne « Hausse de 0 % ».
- **Attendu :** « moins de 0,1 % ».

### [MINEUR] m2 – Deux cas de chargement et de vide non couverts
- **Où :** `AdminDashboardPage.tsx:106` et `:31`
- **Observé :** M11 (squelette hors ligne) et M20 (période précédente ignorée par « plateforme vide ») survivent.
- **Attendu :** dans le test hors ligne, l'absence du statut « Chargement des indicateurs » ; un cas « période vide, précédente active ».

### [MINEUR] m3 – L'exclusion de la copie hors ligne repose sur une liste de noms
- **Où :** `frontend/vite.config.ts:65`, `e2e/admin-dashboard.spec.ts:188`
- **Observé :** un futur écran d'administration au nom absent de la liste entrerait dans la copie hors ligne du public sans qu'aucun test ne le voie. La feuille de style sort aujourd'hui sous le nom `adminTexts-*.css`, couverte par chance du découpage.
- **Attendu :** une règle qui vaut pour les écrans à venir (FE-025 et suivants), par exemple un dossier de sortie propre à l'administration, exclu en bloc et vérifié par l'e2e.

### [MINEUR] m4 – Titres absents hors du tableau affiché
- **Où :** `AdminLayout.tsx:42-56`, `AdminRefused.tsx`
- **Observé :** chargement, erreur et hors ligne du profil n'ont pas de `h1` ; la page « Réservé » garde le titre d'onglet « Boutik224 ».
- **Attendu :** un titre de page et d'onglet dans chaque état.

### [MINEUR] m5 – `/administration/` perd la marque de section courante
- **Où :** `AdminLayout.tsx:32` (`pathname === to`)
- **Observé :** avec une barre finale, « Tableau de bord » n'a plus `aria-current` ; la barre principale, elle, le garde.
- **Attendu :** même règle des deux côtés (`NavLink end`, par exemple).

### [MINEUR] m6 – Aide incomplète sur quelques définitions
- **Où :** `frontend/src/i18n/fr.admin.json:64`
- **Observé :** l'aide de la rétention dit « fermée ou suspendue depuis » ; un compte désactivé compte aussi comme perdu. Rien ne dit que les inscriptions sont comptées par rôle actuel, sans l'équipe interne.
- **Attendu :** compléter ces deux phrases.

### Écart jugé acceptable (non compté)
`fr.admin.json` au lieu de `fr.json` : les textes restent dans `src/i18n/`, en français, et hors du chargement public (2 Ko gzip évités, davantage avec les écrans à venir). CLAUDE.md dit « Textes dans `src/i18n/fr.json` » : la règle mériterait d'être précisée.

## 5. Tâches de suivi proposées
- FE-024-a : M1 et M2 (petit correctif).
- Avec le prochain écran d'administration : m3, m4, m5 ; m1, m2 et m6 au passage.

## 6. Choix à soumettre au responsable produit
- Textes d'administration dans un fichier à part, et mise à jour de la règle dans CLAUDE.md.
- Menu des sections avec une seule entrée, qui répète le titre juste en dessous.
- Entrée « Admin » absente des pages publiques tant que le profil n'a pas été lu.
- Entrée visible à un administrateur sans `is_staff`, qui obtient « Accès refusé » (la masquer demanderait de l'exposer dans le profil, côté API).

## 7. Non vérifié
Vrai backend, téléphone réel, lecteur d'écran réel, Firefox, Safari, Lighthouse, `npm audit`.

## 8. Contre-vérification du 2026-12-31, commit 8da1776

### Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| `npm run lint`, `npm run typecheck`, `npm run build` | sans erreur |
| `npm run api:generate` | aucune différence |
| `npx vitest run --coverage` | 1578 sur 1578, 81 fichiers ; lignes 99,27 %, branches 94,89 %, fonctions 97,83 % ; `features/admin` : lignes 100 %, branches 98,09 % |
| `npx playwright test --workers=3` | 280 sur 280 |
| JavaScript et CSS initiaux (gzip -9) | 118 667 octets (+9 depuis 7fd2525) |
| Copie hors ligne | 49 entrées, aucune sous `assets/admin/` ; aucun morceau public n'importe un morceau d'administration |

Aucune suite pytest ne tournait (`docker top be067-run` : `sleep` seul). Aucun échec par délai.

### Discipline TDD
4e5cad7 et 4cbbe71 (tests) précèdent 3c36f26, 105b6b3 et 5b74af5 (correctifs), qui ne touchent à aucun test. Rouge rejoué : `10 failed | 44 passed (54)` sur 4e5cad7 ; `5 failed, 14 passed` en e2e sur 4cbbe71. Aucun test affaibli : la vérification de `sw.js` par noms de fichiers est remplacée par une vérification du dossier, plus large.

### État des points de la première revue
| Point | État | Preuve |
|---|---|---|
| M1 montants coupés | corrigé | e2e à 360 et 320 px, 150 et 200 % ; captures ; mesure ci-dessous |
| M2 403 après lecture | corrigé | M17 détectée |
| m1 « 0 % » | corrigé | « moins de 0,1 % » ; seuil retiré : détecté |
| m2 squelette, vide | corrigé | M11 et M20 détectées |
| m3 copie hors ligne | corrigé, avec un effet de bord (N1) | tout fichier sous `features/admin` sort dans `assets/admin/` |
| m4 titres | corrigé | tests de titres ; `h1` et onglet retirés : détectés |
| m5 barre finale | corrigé | détecté |
| m6 aides | corrigé | textes conformes à BE-066 et à `shops/selectors.py` |

Mutations rejouées (28, dans des copies) : 26 détectées par Vitest. Survivent M14 (historique, détectée par Playwright depuis la première revue) et M25 (titre d'onglet du 403 retiré de la page : `AdminRefused` le pose déjà au premier affichage ; sans portée pratique).

### Affichage
Regardées : 320 et 360 px à 200 % avec 1 250 000 000 GNF (nombre entier, « GNF » seul à la ligne) ; 360 px clair et sombre et 1280 px clair et sombre à 100 %. L'affichage à 100 % est inchangé, hors la nouvelle aide des inscriptions.

Mesure sur « Encaissé » (taille en px, puis nombre de chiffres à partir duquel le nombre se coupe) :

| Écran | Valeur | Positif | Négatif |
|---|---|---|---|
| 360 px, 100 % | 28 | jamais (jusqu'à 15) | jamais |
| 360 px, 150 % | 39,6 au lieu de 42 | 12 | 11 |
| 360 px, 200 % | 39,6 au lieu de 56 | 12 | 11 |
| 320 px, 200 % | 35,2 au lieu de 56 | 12 | 11 |
| 1280 px, 200 % | 56 | jamais | jamais |

Jusqu'à dix chiffres, positifs ou négatifs, rien ne se coupe. La limite annoncée par le développeur est prudente.

### Points ouverts

#### [MAJEUR] N1 – Un écran d'administration homonyme d'un morceau public retire sa feuille de style de la copie hors ligne
- **Où :** `frontend/vite.config.ts:43-47` (`styleSheets` compare des noms de fichiers, pas des morceaux)
- **Observé :** avec un écran d'essai `src/features/admin/shops/ShopDetails.tsx` et sa feuille de style, la feuille **publique** `ShopDetails-*.css` sort aussi dans `assets/admin/`, donc hors de la copie hors ligne. La vitrine publique ne se rouvre plus sans réseau : `e2e/public-shop.spec.ts:125` échoue (279 sur 280). Les 19 tests d'administration restent verts.
- **Attendu :** seules les feuilles des morceaux d'administration changent de dossier, quel que soit leur nom.
- **Gravité :** sans effet aujourd'hui. À traiter avant le prochain écran d'administration : `ShopDetails`, `CardsPage` ou `HomePage` sont des noms plausibles. La suite complète l'a vu pour `ShopDetails` ; les autres noms n'ont pas été essayés.
- **Reproduire :** dans une copie, ajouter ce fichier, l'importer par `lazy` dans `AppRoutes.tsx`, puis `npx playwright test`.
- **Piste :** repérer les feuilles par leur morceau (`chunk.viteMetadata.importedCss`) plutôt que par leur nom, et vérifier en e2e que toute feuille réclamée par un morceau de la copie hors ligne y figure.

#### [MINEUR] N2 – À police agrandie sur écran étroit, les valeurs n'atteignent pas 200 %
- **Où :** `Admin.module.css:96` et `:108` (`min(…, 11vw)`)
- **Observé :** à 360 px et 200 % du texte, la valeur passe de 28 à 39,6 px (141 %) ; à 320 px, 35,2 px (126 %). Elle tombe au niveau des titres (32 px). Au sens strict, c'est l'échec type F94 du critère WCAG 1.4.4 (texte borné par une unité de fenêtre).
- **Jugement :** MINEUR. La valeur reste au moins aussi grande que le texte courant, rien n'est perdu, le zoom par pincement reste permis, et dès environ 510 px de large les 200 % sont atteints. Écran interne.
- **Au-delà :** un montant de 11 chiffres négatif, ou de 12 positif, se coupe encore à 150 et 200 % (100 milliards de GNF : hors de portée du pilote).

#### [MINEUR] N3 – La mise en garde sous la rétention ne cite pas le compte désactivé
- **Où :** `frontend/src/i18n/fr.admin.json` (`retentionNote`)
- **Observé :** « fermées ou suspendues depuis », alors que l'aide juste en dessous ajoute le compte désactivé.
- **Jugement :** peu gênant. La conclusion (les deux taux ne se comparent pas) reste juste et l'aide est complète. Une incise suffirait.

#### [MINEUR] N4 – Point d'interrogation seul à la ligne
- **Où :** `frontend/src/i18n/fr.admin.json` (`help.signups.question`)
- **Observé :** à 360 px et 100 %, « Qui est compté dans les inscriptions » puis « ? » seul.
- **Attendu :** espace insécable avant « ? ».

### Test intermittent `ShopPage.test.tsx` (hors FE-024, non compté)
**Préexistant.** « Numéro vérifié » est à la fois le libellé du statut et un badge de la démonstration (`demo/ShopDemo.tsx`), chargée à la demande et active sous Vitest. Si la démonstration est déjà chargée au moment de la lecture, `findByText` trouve deux éléments. En retardant la lecture de 800 ms, le test échoue à coup sûr **sur `main` comme sur la branche** (`Found multiple elements`). La branche ne touche ni ce test, ni la démonstration, ni le badge.

Correction conseillée, essayée dans les mêmes conditions (vert) : `findByText(label, { selector: 'p' })`, le statut étant un `<p>` et le badge un `<span>`. Appliquer la même précision au `getByText('Numéro vérifié')` du test « affiche un squelette puis la vitrine ».

### Non vérifié
Vrai backend, téléphone réel (dont le réglage de taille du texte d'Android), lecteur d'écran, Firefox, Safari, Lighthouse, `npm audit`.
