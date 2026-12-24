# Handoff FE-005 – Fondations du style

**Agent :** frontend-react
**Branche :** feat/FE-005-fondations-style (depuis `fix/FE-001-a-base-saine` : à relire et fusionner après elle)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] `src/styles/tokens.css` : variables du §3, clair et sombre (`prefers-color-scheme`), thème forçable par `data-theme` sur `<html>`, plus `--scrim` (voile) et `--border` (bordure décorative).
- [x] `base.css`, `fonts.css` ; plus aucune couleur en dur hors `tokens.css`. Les pages existantes héritent du thème.
- [x] Bricolage Grotesque 700 et Noto Sans 400/600 en WOFF2, hébergées avec l'application, `font-display: swap`, `unicode-range`, latin-ext à la demande, licences OFL dans `public/licences/`.
- [x] Titres en langues nationales (`lang` = `ff`, `fuf`, `sus`, `man`, `emk`) en Noto Sans.
- [x] Motif SVG original (`src/components/ui/Motif.tsx`, variantes `band` de 10 px et `fill`), décoratif.
- [x] Nom de marque dans `src/config/brand.ts`, repris par le manifeste, `index.html` et i18next (`{{brand}}`).
- [x] `formatGnf` (`src/lib/money.ts`) : `150 000 GNF`.
- [x] `theme-color` clair et sombre, lu dans `tokens.css` au build.

Non compris, comme demandé : composants du §5, page `/style`, écrans.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Valeurs du §3, mêmes variables dans les deux thèmes, thème forcé, contrastes texte (4,5) et formes (3), limites connues | unitaire | `src/styles/tokens.test.ts` |
| 2 | Aucune couleur en dur ; variables toutes définies ; liens soulignés, or jamais en texte, danger en contour, focus visible ; polices, `unicode-range`, `:lang`, licences | unitaire | `src/styles/styles.test.ts` |
| 3 | Format GNF sans « FG » ni U+202F | unitaire | `src/lib/money.test.ts` |
| 4 | Motif masqué aux lecteurs d'écran, identifiants uniques, jamais nommé comme un tissu, axe | composant | `src/components/ui/Motif.test.tsx` |
| 5 | Marque écrite à un seul endroit et reprise partout | unitaire | `src/config/brand.test.ts` |
| 6 | Polices locales, latin-ext à la demande, thème du téléphone, `theme-color`, taille des cases à cocher | e2e | `e2e/theme.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE)
```
npm test
 FAIL money.test.ts / brand.test.ts / tokens.test.ts / Motif.test.tsx : module introuvable
 FAIL styles.test.ts : couleurs en dur dans styles.css, index.html, vite.config.ts ;
      liens non soulignés ; fonts.css et licences absents (13 tests en échec)
 Test Files  5 failed | 26 passed (31)      Tests  13 failed | 304 passed (317)
npx playwright test theme
 3 failed (aucune police chargée, fond rgba(0, 0, 0, 0))
Puis, après une régression repérée sur capture :
 ✘ une case à cocher garde une taille de case : attendu [28, 28], obtenu [361, 48]
```

## 4. Résultat final (VERT), sous Node 21.0.0 (Node 22 non disponible sur la machine)
```
npm run api:check   : OK
npm run lint        : OK
npm run typecheck   : OK
npm run test:cov    : 31 fichiers, 403 tests verts ; 98,1 % lignes, 91,39 % branches
                      fichiers ajoutés : 100 % lignes (readTokens.ts 85,71 % branches)
npm run build       : OK
npx playwright test : 43 tests verts
npm audit --omit=dev: 1 modérée (i18next, déjà connue : FE-001 M6)
```
Contrôle ponctuel dans Chromium à 360 px (script hors dépôt, API simulée) sur `/connexion`, `/profil`, `/vitrine`, `/vitrine/photos`, `/vitrine/modifier`, en clair et en sombre : aucune violation axe (WCAG A/AA, contrastes compris), aucun débordement horizontal.

### Poids mesurés (build de production, gzip -9 pour le texte)
| Élément | Poids |
|---------|-------|
| JS initial | 95,1 Ko gzip (95,31 Ko selon Vite) ; limite 200 Ko |
| CSS initial | 1,8 Ko gzip |
| Polices latines (chargées en français) | 49,0 Ko : Bricolage 700 22,4 ; Noto 400 13,1 ; Noto 600 13,5 |
| Polices latin-ext (à la demande) | Bricolage 10,6 ; Noto 400 55,6 ; Noto 600 60,2 Ko |
| Précache PWA | 522 Kio (polices latines comprises, latin-ext exclu) |

## 5. Contrat d'API
Aucun changement, aucun nouvel appel.

## 6. Écrans et parcours
Aucun nouvel écran. Les écrans existants changent d'aspect : couleurs, polices, champs et boutons de 48 px au moins, action principale en terre rouge, boutons secondaires en indigo, danger en contour, cases à cocher alignées avec leur libellé.

## 7. Demandes au backend
Aucune.

## 8. Choix faits par défaut (réversibles, à confirmer par l'utilisateur)
1. Le thème suit le réglage du téléphone, sans bouton.
2. `theme-color` et manifeste : couleur de fond (`--bg`), pas l'indigo.
3. `--border` (`#E0CFB4` / `#4A3A30`) et `--scrim` (brun à 60 % / noir à 70 %) : valeurs ajoutées, absentes du §3.
4. Polices fournies par les paquets `@fontsource/noto-sans` et `@fontsource/bricolage-grotesque` (dépendances verrouillées), avec notre propre `fonts.css`.
5. Le motif n'est encore placé sur aucun écran (la bande d'en-tête recommandée viendra avec l'en-tête, FE-007).
6. Les autres décisions du plan (données de démonstration, hors ligne des cartes, navigation basse) concernent les étapes suivantes. Le commit `2081342 « fix »` n'a pas été réécrit.

## 9. Points d'attention / dette connue (pour FE-006 et suivantes)
- `/profil` montre deux actions principales (« Enregistrer », « Ma vitrine »), contrairement au §3.
- Les messages d'erreur n'ont pas encore d'icône ; les boutons n'ont pas de pictogramme.
- L'étiquette « Cet appareil » et les dates sont sous 16 px.
- En sombre, le motif prend le fond indigo clair de `--brand` : à valider visuellement.
- Les icônes PWA manquent toujours.
- Non vérifié : vrai téléphone Android, Firefox, Safari, lecture en plein soleil, Lighthouse, mode hors ligne réel avec les polices.

## 10. Commits
- test(style): couleurs, contrastes, polices, motif, marque et montants en GNF (rouge)
- test(style): lit correctement les sélecteurs contenant des virgules
- test(style): une case à cocher garde une taille de case (rouge)
- feat(style): variables de couleur, polices hébergées, motif, nom de marque et format GNF
- docs(front): handoff FE-005
