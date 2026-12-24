# Rapport QA FE-012 – front (revue courte)

**Date :** 2026-12-24
**Commit examiné :** 08052c5 (branche `fix/FE-012-entete-police-agrandie`, base `origin/main` 3a8864f)
**VERDICT : APPROUVÉ** (première revue, 08052c5). **Verdict en vigueur : APPROUVÉ sur 3ec08ab**, voir « Contre-revue » en fin de rapport.
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 4

Le débordement signalé par la contre-revue de FE-010 est corrigé de 16 à 32 px. Le MAJEUR 1 est une petite régression à la police normale, corrigeable en une ligne : à traiter de préférence avant la fusion.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| En-tête de 9 à 32 px sans débordement | e4cd651 | fd68f0c | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Rejeu de e4cd651 (code identique à la base) : **4 échecs, 2 réussites** (9, 20, 24, 32 px en échec).

Retrait de chaque changement CSS, un à un (copie jetable, `header-font-size.spec.ts`) :

| Changement retiré | Détecté |
|-------------------|---------|
| `flex-wrap` de `.sign` | oui |
| `and (min-width: 768px)` | oui |
| Seuil `21.1875rem` (retour à 339 px) | non |
| `flex-wrap` de `.top .list` | non |
| `gap: 0 0.5rem` (retour à `0.5rem`) | non (espacement seul) |

## 2. Résultats automatiques
Node 21.0.0 (le projet demande Node 22).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests | `npm test` | 57 fichiers, **1097 passés** (un passage ; couverture non relancée, diff CSS seul) |
| Lint / format, typage | `npm run lint`, `npm run typecheck` | sans erreur |
| Build | `npm run build` | OK ; `index` 110,63 Ko + `schemas` 40,33 Ko + CSS 3,33 Ko gzip |
| Playwright | `CI=1 npx playwright test` | **161 passés** |
| Sécurité, contrat | non lancés | aucun code, dépendance ni schéma modifié |

## 3. Vérifications dans Chromium (base et branche côte à côte)
| Point | Résultat |
|-------|----------|
| Balayage | 9 à 32 px (17 tailles), 320 à 1920 px et abords des seuils, deux thèmes, production (3 entrées) et démo (4 entrées) ; accueil, vitrine (démo), connexion, profil connecté |
| Chevauchements, éléments hors écran | Aucun, sauf « Profil » à 10 et 11 px (MINEUR 1) |
| En-tête à 16 px | Positions identiques à la base, **sauf à 340-343 px en thème clair** (MAJEUR 1) |
| Seuils 767/768 et 80rem | Corrigé à 9 px (la base débordait de 12 px de 720 à 743) |
| Ordre de tabulation | Suit l'ordre visuel, y compris sur trois rangées |
| Nom du bouton de thème | « Sombre » / « Clair » présent dans 80 états, libellé visible ou non |
| axe (en-tête, avec bonnes pratiques) | 80 états, aucune violation |
| Cibles de 48 px | Tenues, sauf la largeur des liens de navigation à 9-11 px (MINEUR 4) |
| Téléphone couché (568×320 à 932×430) | 16 et 24 px sans navigation d'en-tête : inchangé. À 844 et 932 px, la base débordait de 157 à 492 px, la branche de 0 ; l'en-tête atteint 114 px (24 px) et 198 px (32 px), sans être fixé |

## 4. Problèmes
### [MAJEUR] 1. À la police normale, l'en-tête passe sur deux lignes de 340 à 343 px
- **Où :** `frontend/src/components/layout/AppShell.module.css`, `.sign` (`flex-wrap`) et `@media (max-width: 21.1875rem)`.
- **Observé :** police de 16 px, thème clair : le thème et « Profil » passent sous la marque, alignés à gauche ; hauteur 97 px au lieu de 73. La base tient sur une ligne (« Profil » mordait de 4 px sur la marge, sans sortir de l'écran). La marque, le bouton et « Profil » demandent 344 px, alors que le libellé n'est masqué que jusqu'à 339 px. Thème sombre (« Clair », plus court) non touché.
- **Attendu :** une seule ligne de 72 px, comme l'annonce le handoff. Le test « police normale » ne mesure aucune largeur entre 320 et 360.
- **Reproduire :** `/connexion`, fenêtre de 340 px, police « Moyenne », thème clair.
- **Gravité :** aucun débordement ni perte d'usage, et les largeurs courantes (320, 360, 375, 390, 412) ne sont pas concernées : MAJEUR et non BLOQUANT.
- **Piste (non essayée) :** porter le seuil à `21.4375rem` (343 px), avec un test à 340 et 343 px d'abord.

### [MINEUR] 1. « Profil » déborde encore à 10 et 11 px de police
- **Où :** `AppShell.module.css`, `@media (min-width: 80rem) and (min-width: 768px)`.
- **Observé :** 10 px, fenêtre de 800 à 815 px : 8 px de trop ; 11 px, 880 à 887 px : 4 px. Identique sur la base ; même famille que le MINEUR C1 de FE-010, corrigé pour 9 px seulement. Ni les tailles 10 et 11 ni ces largeurs ne sont testées.
- **Attendu :** aucun défilement horizontal.

### [MINEUR] 2. Deux corrections ne sont protégées par aucun test
Le seuil en rem et le `flex-wrap` de la navigation peuvent être retirés sans échec (§ 1). Sans le second, à 32 px et de 768 à 900 px, la navigation empiète sur la marge droite sans sortir de l'écran.

### [MINEUR] 3. Le libellé du thème disparaît dès une police légèrement agrandie
À 17 px, sur un téléphone de 360 px, et à 18 px jusqu'à 381 px, « Sombre » n'est plus affiché alors que la base l'affichait sans déborder (seul le pictogramme reste ; le nom accessible est conservé). Conséquence du choix annoncé (« plus tôt si elle est agrandie ») : à confirmer.

### [MINEUR] 4. Liens de navigation étroits à très petite police (préexistant)
De 9 à 11 px, en navigation d'en-tête, « Accueil » et « Vitrine » mesurent 38 à 47 px de large (48 px de haut). `BottomNav.module.css`, `.top .item` : pas de largeur minimale.

## 5. Hors en-tête, préexistant (à suivre)
La limite du handoff (« Appeler » et « WhatsApp ») est incomplète. À 30-32 px sur 320-340 px : le titre « Artisans et commerces de Conakry » élargit l'accueil de production de 25 px, les pastilles de la vitrine de démonstration débordent (jusqu'à 49 px), et les libellés de la navigation basse se touchent (« Accueil », « Mes cartes »).

## 6. Décisions qui reviennent à l'utilisateur
1. Corriger le MAJEUR 1 avant la fusion (recommandé) ou le suivre à part.
2. Accepter que le thème passe au seul pictogramme dès 17-18 px sur petit téléphone.

## 7. Non vérifié
Firefox, Safari, zoom de texte d'Android, appareil réel, vrai lecteur d'écran, Lighthouse, couverture (non relancée), axe hors de l'en-tête, comparaison pixel à pixel (positions et tailles des éléments comparées).

---

# Contre-revue

**Date :** 2026-12-24
**Commit examiné :** 3ec08abd749122dd163cd90194f741fe3fc52550
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## A. Constats de la première revue
| Constat | État | Vérification |
|---------|------|--------------|
| MAJEUR 1, deux lignes de 340 à 343 px | **levé** | 339 à 345 px : 73 px de haut ; le mot s'affiche à partir de 344 px |
| MINEUR 1, « Profil » hors écran à 10 et 11 px | **levé** avec barres de défilement superposées (mobile, macOS) | 800-815 et 880-887 px : plus rien ; reste un cas avec barres classiques (MINEUR 1 ci-dessous) |
| MINEUR 2, corrections sans test | **levé** | les six retraits ci-dessous font échouer au moins un test |
| MINEUR 3, mot du thème masqué dès 17 px | laissé, décision à confirmer | |
| MINEUR 4, liens étroits à 9-11 px | laissé, préexistant | |

## B. TDD et détection
- 4687f53 sur le code approuvé : **4 échecs, 5 réussites** (10, 11, 32 px, police normale). 244fe46 vient après.
- 828c55e sur le même code : **3 échecs, 6 réussites**. Le seul échec retiré est « 320 : déborde de 15, 0 hors écran » à 32 px, dû au contenu de l'accueil.
- **La mesure sur l'en-tête n'affaiblit pas la détection.** Sur le CSS de la base, l'ancienne et la nouvelle mesure échouent toutes deux sur 7 tests, avec 50 défauts aux mêmes largeurs (cinq diffèrent de 1 px).

| Mutation du CSS de HEAD | Résultat |
|-------------------------|----------|
| Condition `calc()` retirée | 2 échecs |
| `min-width: 768px` retiré | 1 échec |
| Seuil ramené à 339 px / 21.1875rem / 21.375rem | 2 / 1 / 1 échecs |
| `flex-wrap` de `.sign` retiré | 3 échecs |

## C. `calc()` dans la media query
Présent dans les CSS construits (production et démo) : `@media(min-width:80rem)and (min-width: calc(72rem + 96px))and (min-width:768px)`. Il est bien appliqué par Chromium (retrait détecté). La valeur est juste : bord droit de « Profil » = (L - 75rem) / 2 + 73,5rem + 48 px, qui tient dans L dès 72rem + 96 px, hors barre de défilement. À 12 px et au-delà, la condition ne change rien.

## D. Balayage et police normale
| Point | Résultat |
|-------|----------|
| 9 à 32 px (tous les entiers), 320 à 1920 px et abords des seuils, deux thèmes | production 6 762 mesures, démo 9 016 : **0 anomalie** (en-tête débordant, élément hors écran, chevauchement, libellé coupé) |
| 16 px, chaque pixel de 320 à 1920, base contre HEAD | seules différences : **340 à 343 px**, où le mot du thème cède la place au pictogramme (la base l'affichait en mordant de 4 px sur la marge) |
| Captures de l'en-tête à 16 px | 120 identiques au pixel près, 16 différentes, toutes à 340 ou 343 px |

Retrait du `flex-wrap` de `.top .list` : aucun élément ne sort de l'écran. En démo seulement (4 entrées), à 32 px et 768 px, la navigation s'arrête à 14 px du bord au lieu de 48.

## E. Résultats automatiques (Node 21.0.0)
| Vérification | Résultat |
|--------------|----------|
| `npm test` | 1097 passés |
| `lint`, `typecheck` | sans erreur |
| `build` | OK ; `index` 110,63 Ko + `schemas` 40,33 Ko + CSS 3,34 Ko gzip |
| `CI=1 npx playwright test` | **164 passés** |

## F. Problème restant
### [MINEUR] 1. Avec des barres de défilement classiques, « Profil » dépasse encore de 8 px
- **Où :** `frontend/src/components/layout/AppShell.module.css`, condition `calc(72rem + 96px)`.
- **Observé :** une media query compte la barre de défilement, pas la largeur utile. Barre de 15 px imposée par CSS dans Chromium : 8 px de trop à 10 px (816-830), 11 px (888-902) et 12 px, réglage « Petite » (960-974). La base était égale ou pire (jusqu'à 16 px, et 21 px à 18 px de police).
- **Attendu :** aucun débordement.
- **Piste (non essayée) :** `calc(72rem + 112px)`.
- **Limite de la preuve :** barre simulée, pas de Windows réel.

Les MINEUR 3 et 4 de la première revue restent ouverts.

## G. Non vérifié
Firefox, Safari, Windows réel, zoom de texte d'Android, appareil réel, vrai lecteur d'écran, Lighthouse, couverture. axe, ordre de tabulation et téléphone couché n'ont pas été rejoués à part (la suite Playwright passe).
