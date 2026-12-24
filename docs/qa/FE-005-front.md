# Rapport QA FE-005 – front

**Date :** 2026-12-22
**Commit examiné :** b2c0525 (branche `feat/FE-005-fondations-style`, diff contre `fix/FE-001-a-base-saine`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

À fusionner après FE-001-a. Limite : Node 22 n'est pas installé sur la machine ; tout a tourné sous Node 21.0.0, rien n'a été installé globalement.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Couleurs, contrastes, polices, motif, marque, GNF | 90572d0, cf5a4d9 | 03b1041 | oui |
| Taille des cases à cocher | 32b8d7f | 03b1041 | oui |

cf5a4d9 corrige la lecture des sélecteurs contenant `:is(h1, h2, h3)` dans le test, sans affaiblir d'assertion. Le commit `feat` ne modifie aucun test.

Preuve d'échec initiale présente et cohérente : oui. Au commit 32b8d7f : 5 fichiers et 13 tests en échec, 304 verts, comme dans le handoff. Playwright : la commande configurée ne démarre pas à ce commit (`tsc` échoue sur les tests) ; avec `vite build` seul, les 4 tests de `theme.spec.ts` échouent (le handoff en cite 3, puis la case à cocher ; la taille obtenue est 361 × 13 et non 361 × 48, ce dernier chiffre venant d'un état non commité).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Install | `npm ci` | OK |
| Tests + couverture | `npm run test:cov` | 31 fichiers, 403 verts ; 98,1 % lignes, 91,39 % branches |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité | `npm audit --audit-level=high` | échoue, mêmes 12 alertes que la branche de base ; `--omit=dev` : 1 modérée (i18next) |
| Contrat OpenAPI | `npm run api:check` | OK, aucun diff |
| Bundle | `npm run build` | JS initial 95,30 Ko gzip (< 200 Ko) ; CSS 1,78 Ko ; polices latines 49,0 Ko ; latin-ext 126,5 Ko hors précache ; précache 522,11 Kio |
| Lighthouse | non lancé | – |
| Playwright | `npx playwright test` | 43 verts |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre / contrôle QA | OK |
|---------|----------------------------------|----|
| Variables identiques au §3 | `tokens.test.ts` ; les 13 lignes relues et contrastes recalculés | oui |
| Thème système et thème forcé | `tokens.test.ts`, `theme.spec.ts` ; 6 combinaisons (système clair/sombre × aucun, `light`, `dark`) contrôlées dans Chromium, `color-scheme` compris | oui |
| Deux blocs sombres identiques | `tokens.test.ts` | oui |
| Aucune couleur en dur hors `tokens.css` | `styles.test.ts` ; vrai aujourd'hui, test contournable (voir ci-dessous) | oui |
| Polices hébergées, `swap`, `unicode-range` | `styles.test.ts`, `theme.spec.ts` ; les 6 plages sont identiques à celles des paquets | oui |
| `ɓ ɗ ŋ ɲ ƴ` et majuscules | contrôle CDP : toutes les polices Noto web les rendent (400 et 600), ainsi que `ɛ ɔ` | oui |
| latin-ext à la demande | `theme.spec.ts` | oui |
| Polices latines hors ligne | contrôle QA : rechargement hors ligne, les 3 polices se chargent | oui |
| Licences OFL | identiques aux fichiers `LICENSE` des paquets, présentes dans `dist/licences/` | oui |
| Motif SVG original, décoratif | `Motif.test.tsx` ; rendu contrôlé ; `aria-hidden` ; aucune mention « léppi » | oui |
| Constante de marque | `brand.test.ts` ; page, manifeste et textes | oui |
| Format `150 000 GNF` | `money.test.ts` | oui |
| `theme-color` clair et sombre | `theme.spec.ts`, `dist/index.html` | oui |
| Pas de régression à 360 px | 6 pages et la page d'erreur, clair et sombre, API simulée : aucune violation axe, aucun débordement, plus de cible sous 48 px (la base en avait : 36 et 37 px) | oui |

Contrastes recalculés (fond / carte / zone secondaire) :
| Paire | Clair | Sombre |
|-------|-------|--------|
| `--text` | 16,60 / 18,02 / 14,09 | 16,14 / 14,42 / 12,51 |
| `--text-muted` | 6,07 / 6,59 / 5,15 | 9,70 / 8,67 / 7,52 |
| `--brand` | 12,53 / 13,60 / 10,64 | 9,32 / 8,33 / 7,22 |
| `--success` | 5,96 / 6,47 / 5,06 | 9,70 / 8,67 / 7,52 |
| `--danger` | 6,02 / 6,54 / 5,11 | 9,27 / 8,29 / 7,18 |
| `--border-input` | 3,93 / 4,27 / 3,34 | 5,82 / 5,20 / 4,51 |
| `--accent` | 1,85 / 2,01 / 1,57 | 11,06 / 9,88 / 8,57 |
| `--on-primary` sur `--primary` | 6,35 | 7,56 |
| `--on-accent` sur `--accent` | 8,98 | 11,06 |

L'or en clair est sous 3:1 : limite connue, il n'est utilisé comme texte nulle part.

## 4. Problèmes

### [MAJEUR] Le test « aucune couleur en dur » se contourne facilement
- **Où :** `frontend/src/styles/styles.test.ts:14-21` (couleurs) et `:50-54` (or en texte).
- **Observé :** avec les fichiers ci-dessous ajoutés sous `src/`, les 67 tests du fichier restent verts :
  - `.css` : `teal`, `darkred`, `lightgray`, `crimson`, `hwb()`, `oklab()`, `color(srgb …)`, `color: var( --accent)` ;
  - `.tsx` : `style={{ color: 'red', background: 'white' }}`, `fill="black"`, `stroke="navy"` (les couleurs nommées ne sont cherchées que dans les `.css`).
  Les `.svg` et `public/` ne sont pas lus.
- **Attendu :** liste complète des couleurs nommées CSS, toutes les fonctions de couleur, couleurs nommées cherchées aussi dans `style={{}}`, `fill` et `stroke` des `.tsx`, fichiers `.svg` inclus (ou Stylelint avec `color-named: never` et `color-no-hex`).
- **Reproduire :** créer `src/qa/bad.css` et `src/qa/Bad.tsx` avec ces valeurs, puis `npx vitest run src/styles/styles.test.ts`. Le code actuel, lui, ne contient aucune couleur en dur.

### [MAJEUR] Non vérifié sous Node 22
- **Où :** `frontend/package.json:7` (`engines: >=22`, hérité de FE-001-a).
- **Observé :** `node -v` renvoie `v21.0.0` ; aucune CI frontend.
- **Attendu :** vérifications vertes sous Node 22 avant la fusion.

### [MINEUR] Motif en sombre peu contrasté
- **Où :** `frontend/src/components/ui/Motif.module.css:11-25`, classes `.ground`, `.lozenge`, `.stroke`.
- **Observé :** sur le fond `--brand` clair, losanges à 1,19:1 et traits à 1,23:1 ; seuls les chevrons ressortent nettement (9,32:1). Les formes restent perceptibles par la teinte à l'écran, probablement pas en plein soleil.
- **Attendu :** à valider par l'utilisateur avant de placer le motif (FE-007) ; décoratif, donc hors exigence WCAG.

### [MINEUR] Deux actions principales sur `/profil` et sur `/vitrine`
- **Où :** `frontend/src/features/profile/ProfilePage.tsx:47`, `frontend/src/features/shop/ShopPage.tsx:64` et `:72`.
- **Observé :** « Enregistrer » et « Ma vitrine » ; « Écrire sur WhatsApp » et « Modifier ma vitrine », tous en terre rouge. Le handoff ne cite que `/profil`.
- **Attendu :** une seule par écran (§3). Écrans hors périmètre : suivi FE-006 et suivantes.

### [MINEUR] Titres en français contenant un caractère étendu : deux polices dans le même mot
- **Où :** `frontend/src/styles/base.css` (règle `:lang` seulement).
- **Observé :** dans un titre sans attribut `lang` (nom de vitrine saisi), `ŋ` vient de Bricolage 700, mais `ɓ ɗ ɲ ƴ` retombent sur Noto Sans 600.
- **Attendu :** acceptable pour l'instant ; à trancher quand les noms en langues nationales seront affichés.

### [MINEUR] `formatGnf` accepte des montants invalides
- **Où :** `frontend/src/lib/money.ts:7-9`.
- **Observé :** `NaN` donne `NaN GNF`, `Infinity` donne `∞ GNF`, `-0.4` donne `-0 GNF`. La fonction n'est encore appelée nulle part.
- **Attendu :** refuser ou remplacer les valeurs non finies ; pas de `-0`.

### [MINEUR] Messages de champ sans style d'erreur
- **Où :** `frontend/src/features/shop/ShopForm.tsx:31` (classe `field-error`, définie dans aucune feuille).
- **Observé :** ces messages ont la couleur du texte courant. Antérieur à ce lot.
- **Attendu :** couleur, icône et mot (§3), avec les composants de FE-006.

## Non vérifié
Node 22, vrai téléphone Android, Firefox, Safari, plein soleil, Lighthouse, budget de 300 Ko de l'accueil (écran non construit), Stryker. Le thème forcé ne change pas `theme-color` (aucun sélecteur de thème pour l'instant ; à prévoir avec la page `/style`).

## 5. Tâches de suivi proposées
1. (FE) Durcir le test des couleurs ou ajouter Stylelint.
2. (FE/Ops) Valider sous Node 22.
3. (FE, FE-006) Une action principale par écran, erreurs de champ avec icône, `theme-color` selon le thème forcé.
4. (Décision) Aspect du motif en sombre.
5. (FE) Valeurs invalides dans `formatGnf` avant son premier usage.
