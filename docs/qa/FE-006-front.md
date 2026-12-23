# Rapport QA FE-006 – front

**Date :** 2026-12-23
**Commit examiné :** cfde15a (branche `feat/FE-006-composants-style`, diff contre `fix/FE-001-b-reserves-qa`)
**VERDICT : REJETÉ**
BLOQUANT : 2 · MAJEUR : 1 · MINEUR : 6

Node 22 absent : tout a tourné sous Node 21.0.0, rien n'a été installé globalement.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat / fix | Ordre respecté |
|--------------|-------------|-------------------|----------------|
| Composants, motif, QR | ccb45f7 | 23951c4 | oui |
| Page `/style`, précache | 70bd47b | 644b8c5 | oui |
| Message fixé à l'écran | 20e40e8 | 096fe03 | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée : ccb45f7 donne 9 fichiers et 7 tests en échec, 470 verts ; 70bd47b donne 6 tests en échec sur la page. 644b8c5 modifie `e2e/style.spec.ts` (captures, vrai collage clavier) sans affaiblir d'assertion.

Mutations manuelles (Stryker non installé) : 11 mutants sur OTP, fidélité, message, fenêtres, bouton et téléphone ; 10 tués. Survivant : la garde `if (next === value) return` de `OtpInput.tsx`.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Contrat OpenAPI | `npm run api:check` | OK, aucun diff |
| Lint / format, typage | `npm run lint`, `npm run typecheck` | OK |
| Tests + couverture | `npm run test:cov` | 41 fichiers, 611 verts ; 98,35 % lignes, 91,67 % branches |
| Playwright | `npx playwright test` | 54 verts |
| Bundle production | `npm run build` | JS initial 95,7 Ko gzip -9 (< 200 Ko) ; CSS 1,94 Ko ; précache 524 Kio |
| Démonstration | `npm run build:demo` | `/style` à la demande : JS 15,5 Ko, CSS 3,3 Ko, encodeur QR 4,05 Ko ; précache 535 Kio |
| `/style` en production | `dist/` et `sw.js` | aucun fragment `StylePage`, aucun texte du guide, aucune donnée de démonstration |
| Sécurité | `npm audit` | 12 alertes, même total que la base ; `--omit=dev` : 1 modérée (i18next) |
| Dépendances | registre npm | `lucide-react` 1.95.0, ISC, sans dépendance, maintenu ; `uqr` 0.1.3, MIT, sans dépendance, équipe unjs, version 0.x |
| Lighthouse | non lancé | – |

## 3. Couverture des critères d'acceptation
| Critère | Test / contrôle QA | OK |
|---------|--------------------|----|
| 21 composants du §5 présents | lecture du code et de `/style` | oui |
| États désactivé, chargement, erreur | tests de composants, captures | oui (tableau du handoff exact) |
| Fenêtres : piège, Échap, retour du focus | `overlays.test.tsx`, `style.spec.ts`, contrôle Chromium | oui ; arrière-plan non `inert` (MINEUR 1) |
| OTP : collage, champ unique lisible | `fields.test.tsx`, `style.spec.ts` | collage oui ; **correction au toucher non** (BLOQUANT 1) |
| Message temporaire | `feedback.test.tsx`, `style.spec.ts` | **non** (BLOQUANT 2) |
| Zones tactiles de 48 px | contrôle QA à 360 px | partiel (MINEUR 3) |
| Texte à 16 px | contrôle QA | partiel (MINEUR 4) |
| Contrastes clair et sombre, motif, QR | `tokens.test.ts`, axe (0 violation) | oui |
| État jamais porté par la couleur seule | captures (icône, coche, mot, trait) | oui |
| `prefers-reduced-motion` | aucune animation en cours avec réduction | oui |
| Textes via i18next | lecture des composants | oui |
| Données de démonstration signalées et séparées, aucun endpoint ni type d'API inventé | `src/demo/data.ts`, aucun appel dans composants ou guide | oui |
| Aucun cliché du §2, aucune mention « léppi » | captures, recherche dans `src` et `public` | oui |
| Pas de régression des pages existantes (`:where()`) | styles calculés identiques à la base pour tous les éléments de `/connexion`, `/profil`, `/vitrine`, `/vitrine/modifier`, `/vitrine/nouvelle`, `/vitrine/photos`, clair et sombre, API simulée | oui (états survol, focus et désactivé non comparés) |

## 4. Problèmes

### [BLOQUANT] 1. Saisie OTP : toucher la première case insère le chiffre au milieu du code
- **Où :** `frontend/src/components/ui/OtpInput.tsx:40-45` et `:55-57` ; `OtpInput.module.css`, `.input` (texte et curseur transparents).
- **Observé :** le vrai champ garde un curseur invisible, placé là où l'on touche. Sur Chromium, émulation Pixel 5 :
  - saisir `123`, toucher la première case, saisir `4` : valeur `1423` ; deux effacements : `23` ;
  - saisir `048213`, toucher la première case, saisir `9` : valeur `094821`. Le dernier chiffre disparaît et, la valeur faisant 6 chiffres, `onComplete` est appelé avec un code faux (un essai sur les tentatives permises serait consommé).
- **Attendu :** les chiffres s'ajoutent et s'effacent à la fin, comme le montrent les cases ; par exemple replacer la sélection en fin de champ à chaque focus, toucher et changement, sans casser le collage.
- **Reproduire :** `npm run build:demo && npx vite preview --outDir dist-demo`, ouvrir `/style`, champ « Code reçu par SMS ».

### [BLOQUANT] 2. Après une fermeture par « Fermer », le message suivant ne disparaît plus
- **Où :** `frontend/src/components/ui/Toast.tsx:24`, `:30`, `:41-44`.
- **Observé :** le clic sur « Fermer » passe `held` à vrai (focus, survol). Le bloc est retiré sans `blur` ni `mouseleave` pris en compte, et `Toast` reste monté : `held` ne revient jamais à faux. Le message de succès suivant est encore là après 8 s (durée 5 s), à la souris, au toucher et au clavier.
- **Attendu :** remettre `held` à faux quand le message se ferme ou change ; ajouter le test « fermer, rouvrir, attendre ».
- **Reproduire :** sur `/style`, « Message de succès », « Fermer », « Message de succès », éloigner la souris.

### [MAJEUR] 1. Non vérifié sous Node 22
- **Où :** `frontend/package.json` (`engines`). Aucune CI frontend.

### [MINEUR] 1. Arrière-plan des fenêtres non `inert`
- **Où :** `ConfirmDialog.tsx:43-50`, `FilterSheet.tsx:27-35`, `useModal.ts`.
- **Observé :** `#root` n'a ni `inert` ni `aria-hidden`. Le clavier est bien piégé et `aria-modal` est posé ; un lecteur d'écran en exploration peut tout de même sortir selon le lecteur.
- **Attendu :** `inert` sur `#root` tant que la fenêtre est ouverte (elle est déjà en portail).

### [MINEUR] 2. Focus perdu après la fermeture du message
- **Où :** `Toast.tsx` ; après « Fermer », `document.activeElement` est `body`.

### [MINEUR] 3. Champs de texte : 44 px touchables
- **Où :** `Field.module.css:47`.
- **Observé :** l'`input` mesure 44 px dans un cadre de 48 px ; toucher le bord ou l'indicatif ne donne pas le focus. Le contrôle e2e (`style.spec.ts:35`) exclut les champs.

### [MINEUR] 4. Badges à 14 px
- **Où :** `Badge.module.css:10`.
- **Observé :** le contrôle « 16 px » de `style.spec.ts:40-42` ne regarde pas les `span` ; le handoff l'annonce plus large qu'il n'est.

### [MINEUR] 5. Erreurs de champ non annoncées en direct
- **Où :** `FieldMessage.tsx`, utilisé par `TextField`, `OtpInput`, `RatingInput`.
- **Observé :** reliées par `aria-describedby`, sans zone d'annonce : une erreur serveur qui arrive alors que le champ a déjà le focus n'est pas lue. À prévoir à l'intégration.

### [MINEUR] 6. Garde OTP sans test
- **Où :** `OtpInput.tsx:43` : la retirer ne fait échouer aucun test (`onComplete` pourrait être rappelé).

## Non vérifié
Node 22, vrai téléphone Android (dont le menu « Coller » et le remplissage automatique du SMS), Firefox, Safari, lecteur d'écran réel, plein soleil, lecture du QR par un appareil, Lighthouse, Stryker.

## 5. Tâches de suivi proposées
1. (FE, avant fusion) BLOQUANT 1 et 2, avec leurs tests écrits d'abord.
2. (FE) `inert`, retour du focus après le message, 48 px sur les champs, taille des badges, annonce des erreurs.
3. (FE) Étendre les contrôles e2e des cibles et du texte aux champs et aux `span`.
4. (FE/Ops) Node 22 et CI frontend.

---

## Seconde revue

**Date :** 2026-12-23
**Commit examiné :** e152a7a (`git diff 0c0aeec..HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

Exécution dans un worktree temporaire, retiré ensuite, sous Node 21.0.0.

### 1. Discipline TDD
| Comportement | Commit test | Commit fix | Rouge rejoué |
|--------------|-------------|------------|--------------|
| Code, message, fenêtres, champs, badges | fd87109 | 9f79341 | 20 échecs, 613 verts |
| Couleurs en majuscules, `fillStyle` | f37e4ea | bf5350e | 8 échecs, 635 verts |
| Session (réserves FE-001-b) | 7625218 | 345219e | 17 échecs, 643 verts |

Ordre respecté. La sortie de l'échec initial de ces corrections n'est pas dans les handoffs (MINEUR 6).

### 2. Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| `api:check`, `lint`, `typecheck` | OK |
| `test:cov` | 42 fichiers, 661 verts ; 98,64 % lignes, 92,06 % branches |
| `build`, `build:demo` | OK ; JS initial 95 952 octets gzip -9, CSS 1 944 ; précache 525 Kio (démo 536) |
| Playwright | 60 verts |
| `/style` en production | absente de `sw.js` et de `dist/assets` |
| `npm audit --omit=dev` | 1 modérée (déjà connue) |

Mutations manuelles : OTP, message, `inert`, champs tous tués par les tests unitaires ou e2e, sauf l'écouteur `selectionchange` (survit aux deux) et la garde `!el.hasAttribute('inert')`.

### 3. Réserves de la première revue
| Réserve | Contrôle QA (Chromium, Pixel 5 tactile, composant réel en `StrictMode`) | État |
|---------|------------------------------------------------------------------------|------|
| BLOQUANT 1 | `123`, toucher la 1re case, `4` : `1234` ; code complet puis `9` : inchangé ; correction du 3e chiffre par 4 effacements : `049213` ; SMS entier collé : `048213` ; insertion d'un bloc sur saisie partielle ou code refusé : code proposé ; lecture seule pendant la vérification (frappe, effacement, collage sans effet) ; `onComplete` une fois par code affiché | levé |
| BLOQUANT 2 | souris, toucher, clavier : le message suivant disparaît ; focus rendu au déclencheur, ou au champ quitté | levé |
| MINEUR 1 | fenêtres superposées : la fenêtre du dessous devient inerte puis se réactive ; fermeture des deux et Échap : plus aucun `inert` | levé |
| MINEUR 2, 3, 4 | focus, 48 px et 16 px à 360 px (cases à cocher comprises, filtres ouverts) | levés |
| MINEUR 5 | zone d'annonce en place avant l'erreur ; reste un imbriquement (MINEUR 3 ci-dessous) | levé en partie |
| MINEUR 6 | mutant tué | levé |
| MAJEUR 1 | Node 22 absent, aucune CI frontend | ouvert |

Pages existantes : seuls les boutons de reprise ont changé, sans classe ni style nouveau ; les CSS modifiés ne sont pas utilisés par ces pages. Pas de comparaison de styles calculés refaite.

### 4. Problèmes
#### [MAJEUR] 1. Non vérifié sous Node 22
- **Où :** `frontend/package.json` (`engines`).

#### [MINEUR] 1. Code complet : rien n'indique comment corriger
- **Où :** `frontend/src/components/ui/OtpInput.tsx:111-114`, `otpValue.ts:35-36`.
- **Observé :** après un code refusé, la 6e case reste entourée comme active, mais un chiffre tapé est ignoré sans retour. Il faut deviner qu'on efface (ou coller un code entier).
- **Attendu :** à l'intégration, vider le champ après un refus, ou dire « effacez pour corriger » et ne pas montrer de case active quand le code est complet.

#### [MINEUR] 2. Tout sélectionner sur 2 chiffres puis taper le second
- **Où :** `otpValue.ts:35-38`.
- **Observé :** `12`, tout sélectionner, `2` : le champ affiche `1` au lieu de `2` (pris pour un effacement). Uniquement avec 2 chiffres.

#### [MINEUR] 3. Annonces imbriquées
- **Où :** `DataTable.tsx:77`, `LoyaltyCard.tsx:39`, `QrCode.tsx:46`.
- **Observé :** `FieldMessage` sans `announce={false}` dans un `role="alert"` : zone `polite` dans une zone d'alerte, double lecture possible selon le lecteur (non vérifié sur un lecteur réel).

#### [MINEUR] 4. Message temporaire inerte pendant une fenêtre
- **Où :** `useModal.ts:43-46`.
- **Observé (lecture du code) :** `Toast` est rendu dans `#root` ; affiché pendant qu'une fenêtre est ouverte, il serait ni lu ni touchable. Aucun écran ne le fait aujourd'hui.

#### [MINEUR] 5. Gardes sans test
- `OtpInput.tsx:53-59` (`selectionchange`), `useModal.ts:44` (fenêtres superposées).

#### [MINEUR] 6. Traces du cycle
- Handoffs §12 et §10 sans sortie rouge. 9f79341 laisse `brand.test.ts` en échec (corrigé par 3aa5fab).

### Non vérifié
Node 22, vrai téléphone Android ou iOS (menu « Coller », poignées, remplissage automatique du SMS, clavier en lecture seule), Firefox, Safari, lecteur d'écran réel, lecture du QR, Lighthouse, Stryker.
