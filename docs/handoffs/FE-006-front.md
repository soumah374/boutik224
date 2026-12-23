# Handoff FE-006 – Composants du style et page /style

**Agent :** frontend-react
**Branche :** feat/FE-006-composants-style (depuis `fix/FE-001-b-reserves-qa` : à fusionner après FE-001-a, FE-005 et FE-001-b)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] Composants du §5 dans `src/components/ui/`, chacun avec son CSS Module ou un module partagé (`Field`, `Card`, `Overlay`, `Rating`).
- [x] Icônes Lucide importées une par une ; pictogrammes ciseaux, clé, prise, marmite, téléphone (Lucide) et peigne (dessiné sur la même grille).
- [x] Page `/style` chargée à la demande, avec bascule claire/sombre limitée à cette page (`theme-color` compris).
- [x] `/style` présente en développement et avec `npm run build:demo`, absente de `npm run build`, hors du JS initial et du précache.
- [x] Motif relisible en sombre et en clair (jetons `--motif-*`, chaque forme à 3:1 au moins sur son fond).
- [x] Données d'exemple dans `src/demo/`, signalées « Données de démonstration ». Aucun endpoint, aucun type d'API simulé.

### États couverts
| Composant | Désactivé | Chargement | Erreur |
|-----------|-----------|------------|--------|
| Bouton (4 variantes) | oui | oui | sans objet |
| Champ, téléphone | oui | oui | oui |
| Code OTP | oui | oui | oui |
| Saisie de note | oui | sans objet | oui |
| Carte d'annonce, d'artisan | sans objet | squelette | photo absente ou introuvable |
| Carte de fidélité | sans objet | oui | oui, « Réessayer » |
| QR code | sans objet | oui | oui |
| Étiquette de métier à choisir | oui | sans objet | sans objet |
| Filtres, confirmation | oui | oui | oui |
| Tableau | sans objet | oui | oui, plus vide |

Survol et focus visible sont portés par le CSS : la page ne les fige pas, on les voit à la souris et au clavier. Badges, note affichée, avis, squelette, état vide, bandeau et navigation n'ont pas d'état désactivé ni d'erreur.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Bouton : nom, icône décorative, clavier, désactivé, chargement sans double envoi | composant | `Button.test.tsx` |
| 2 | Champs : libellés, erreurs, indicatif, collage du numéro et du code, note au clavier | composant | `fields.test.tsx` |
| 3 | Cartes, badges, étiquettes, note, avis (texte jamais interprété) | composant | `cards.test.tsx` |
| 4 | Panneau bas et confirmation : focus piégé et rendu, Échap, envoi en cours | composant | `overlays.test.tsx` |
| 5 | Message temporaire, squelette, état vide, hors ligne | composant | `feedback.test.tsx` |
| 6 | Fidélité « 6 sur 10 », coche, animation ; QR ; navigation ; tableau | composant | `loyalty`, `QrCode`, `navigation` |
| 7 | Contrastes du motif et du QR | unitaire | `src/styles/tokens.test.ts` |
| 8 | Page `/style` : sections, numéros fictifs, thème, axe | composant | `StylePage.test.tsx` |
| 9 | Deux thèmes × 360 et 1280 px : axe (fenêtres comprises), débordement, cibles de 48 px, texte de 16 px ; collage réel ; animation réduite ; précache ; production sans `/style` | e2e | `e2e/style.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE)
```
npm test (composants)      Test Files 9 failed | 31 passed ; Tests 7 failed | 470 passed
   8 fichiers : module introuvable ; contrastes --motif-* et --qr-* absents
npm test (style-guide)     Tests 6 failed (6)
playwright -g temporaire   toBeInViewport : viewport ratio 0
```

## 4. Résultat final (VERT), sous Node 21.0.0
```
npm run api:check   : OK
npm run lint        : OK
npm run typecheck   : OK
npm run test:cov    : 41 fichiers, 611 tests verts ; 98,35 % lignes, 91,67 % branches
npm run build       : OK
npx playwright test : 54 tests verts
npm audit --omit=dev: 1 modérée (i18next, déjà connue)
npm audit           : 12 alertes (8 modérées, 2 hautes, 2 critiques), même total que la base
```

### Poids mesurés (gzip -9)
| Élément | Production | Démonstration |
|---------|-----------|---------------|
| JS initial (limite 200 Ko) | 95,79 Ko | 95,87 Ko |
| CSS initial | 1,94 Ko | 1,94 Ko |
| Page `/style` (à la demande) | absente | JS 15,45 Ko, CSS 3,30 Ko |
| Encodeur QR (à la demande) | non émis (aucun écran ne l'utilise encore) | 4,05 Ko |
| Précache | 524 Kio | 535 Kio |

## 5. Contrat d'API
Aucun changement, aucun nouvel appel.

## 6. Écrans et parcours
- `/style` seul. Voir : `npm run dev` puis `/style`, ou `npm run build:demo && npx vite preview --outDir dist-demo`.
- Captures (360 et 1280 px, clair et sombre, filtres, confirmation, message) : `/private/tmp/claude-501/s/974462269373/scratchpad/shots/fe006/` (dossier temporaire ; `SHOTS_DIR=<dossier> npx playwright test style` les régénère).

## 7. Demandes au backend
Aucune.

## 8. Dépendances ajoutées
- `lucide-react` : icônes imposées par la spécification.
- `uqr` (MIT, sans dépendance) : fournit la matrice du QR, dessinée en SVG par React, sans injection de HTML. Chargée par `import()`. Version 0.x : à surveiller.

## 9. Choix faits par défaut (à confirmer)
1. Démonstration = mode Vite `demo` (`npm run build:demo`), sans variable d'environnement.
2. Motif : fond indigo foncé dans les deux thèmes (`#1F2A5C` clair, `#2A3670` sombre). Jetons `--motif-*` et `--qr-*` ajoutés, absents du §3.
3. Photo absente : emplacement neutre, pictogramme et bande de motif (le motif plein écrasait les cartes).
4. Code OTP : un seul champ réel sous six cases, pour le collage et la saisie automatique.
5. Pictogrammes de métiers indexés par des clés d'interface, sans lien avec les codes du référentiel : la correspondance est à faire à l'intégration.
6. Bandeau hors ligne sur `--surface-2` avec contour, moins éblouissant en sombre.
7. `styles.css` : sélecteurs `button[type='button']`, `button:disabled`, cases et boutons radio passés en `:where()`, pour que les classes des composants les remplacent.

## 10. Points d'attention / dette connue
- Les écrans existants n'utilisent pas encore ces composants (hors périmètre) : deux actions principales sur `/profil` et `/vitrine`, « Réessayer » de l'`ErrorBoundary` toujours secondaire.
- Le motif apparaît plusieurs fois sur `/style` (guide) ; la règle « un emplacement par écran » est à tenir sur les écrans. Une liste de cartes sans photo répète la bande.
- Fenêtres : focus piégé par le code, l'arrière-plan n'est pas rendu `inert`.
- Non vérifié : Node 22, vrai téléphone Android, Firefox, Safari, lecteur d'écran réel, plein soleil, lecture du QR par un appareil, Lighthouse.

## 11. Commits
- test(ui): composants du §5, motif lisible et QR code (rouge)
- feat(ui): composants du §5, motif lisible en clair et en sombre
- test(style): page /style, thèmes, débordement et précache (rouge)
- feat(style): page /style en développement et démonstration, défauts visuels corrigés
- test(ui): le message temporaire reste visible à l'écran (rouge)
- fix(ui): message temporaire fixé à l'écran, textes du guide par i18next
- docs(front): handoff FE-006

## 12. Corrections après le rapport QA (`docs/qa/FE-006-front.md`, REJETÉ)

### Saisie du code : comportement retenu
| Geste | Effet |
|-------|-------|
| Toucher ou cliquer une case | Le curseur (invisible) revient à la fin ; les cases montrent où la saisie agit |
| Frappe, effacement | Toujours à la fin, même si le curseur a été déplacé autrement |
| Code complet puis un chiffre | Ignoré : rien n'est perdu, `onComplete` n'est pas rappelé |
| Tout sélectionner (clavier, menu) puis saisir ou coller | Remplace le code |
| Collage contenant un code de 6 chiffres (SMS entier compris) | Remplace la saisie par ce code ; « Boutik224 » n'est pas pris pour le début du code |
| Collage de plus de 6 chiffres sans code isolé | Ignoré |
| Code inséré d'un bloc par le clavier | Le code proposé, entier |
| Vérification en cours (`loading`) | Champ en lecture seule |

`onComplete` ne part que pour une valeur transmise à `onChange`, donc affichée dans les cases. Les règles sont dans `otpValue.ts`.

### Défauts et tests
| Réserve | Correctif | Test |
|---------|-----------|------|
| BLOQUANT 1, code au toucher | ci-dessus | `fields.test.tsx` ; `style.spec.ts` « au doigt » (Pixel 5 tactile ; `1423` et `094821` reproduits en rouge) |
| BLOQUANT 2, message suivant figé | survol et focus portés par le message affiché, oubliés à la fermeture | `feedback.test.tsx` (souris, toucher, clavier), `style.spec.ts` |
| MINEUR 1, arrière-plan | `inert` sur les autres enfants de `body` tant que la fenêtre est ouverte | `overlays.test.tsx` |
| MINEUR 2, focus après « Fermer » | rendu à l'élément d'origine | `feedback.test.tsx` |
| MINEUR 3, champs à 44 px | saisie à 48 px ; toucher le cadre ou l'indicatif donne le focus | `style.spec.ts` |
| MINEUR 4, badges à 14 px | 16 px | `style.spec.ts` |
| MINEUR 5, erreurs non annoncées | zone `aria-live="polite"` en place avant l'erreur (sauf dans les fenêtres, déjà en `role="alert"`) | `fields.test.tsx` |
| MINEUR 6, garde OTP sans test | test « code complet » ; mutation rejouée : tuée | `fields.test.tsx` |
| Contrôles e2e | cibles de 48 px étendues aux `input` et `textarea`, texte de 16 px aux `span`, `input` et `select` | `style.spec.ts` |

Non corrigé : MAJEUR 1 (Node 22 absent de la machine, aucune CI frontend).

Non vérifié : vrai téléphone Android (menu « Coller », poignée du curseur, remplissage automatique du SMS, simulé ici par une insertion d'un bloc), Firefox, Safari, lecteur d'écran réel.

### Résultat après corrections (Node 21.0.0)
```
api:check, lint, typecheck, build : OK
test:cov    : 42 fichiers, 661 tests verts ; 98,61 % lignes, 91,97 % branches
playwright  : 60 tests verts
JS initial  : 95,95 Ko gzip -9 ; CSS 1,94 Ko ; précache 525 Kio
/style (démonstration) : JS 16,18 Ko, CSS 3,34 Ko ; précache 536 Kio
audit --omit=dev : 1 modérée (déjà connue)
```
