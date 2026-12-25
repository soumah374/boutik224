# Rapport QA FE-018 – front

**Date :** 2026-12-25
**Commit examiné :** b8006fb (contre-revue ; première revue sur 8abe826, base origin/main 16c2ece)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 2

Les sections 1 à 5 décrivent la première revue (8abe826). L'état actuel est en section 6.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Vitrines, « Ma vitrine », formulaire, numéros, cadre du motif | c3d0a08 | 8abe826 | oui |

Preuve d'échec initiale : rejouée sur c3d0a08 (dossiers shop, ui, auth, lib) : 17 échecs, 480 réussites, plus `phone.test.ts` dont le module n'existait pas. Le nombre d'échecs est celui du handoff.

Tests modifiés dans le commit `feat` : deux attentes de numéro (`LoginDirectCode`, `LoginResend`), déclarées au handoff. `stryker` non lancé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | vert, seuils tenus ; `phone.ts` 100 %, `ShopForm.tsx` 100 % des lignes |
| Lint / format | `npm run lint` | vert |
| Typage | `npm run typecheck` | vert |
| Sécurité (audits) | `npm audit --audit-level=high` | 12 alertes (2 hautes, 2 critiques), comme à la revue FE-017 ; aucune dépendance modifiée |
| Migrations | – | sans objet |
| Contrat OpenAPI | `npm run api:check` | vert, `openapi/` non modifié |
| Bundle / Lighthouse | build de Playwright | JS initial 111,99 Ko gzip ; Lighthouse non lancé |
| Playwright | `npx playwright test --workers=5` | 1re exécution : 213 verts, 1 échec (MAJEUR 2) ; 2e : 214 verts |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Cartes, en-tête, une action principale, un motif au plus | ShopDesign.test.tsx ; vitrine-gestion-maquette.spec.ts | oui |
| Comportement inchangé | suites Shop*.test.tsx ; contrôles ci-dessous | oui |
| Numéro : +224 fixe, forme nationale envoyée | fields.test.tsx, phone.test.ts, ShopDesign.test.tsx | oui (réserves MAJEUR 1, MINEUR 2) |
| Points mineurs de FE-017 | fields, Motif.test.tsx, LoginPage.test.tsx, parcours du profil | oui |
| 360/768/1280, deux thèmes, 48 px, axe, 200 % | parcours maquette et contrôles QA | oui (réserve MINEUR 1) |
| Aucun endpoint, champ ni dépendance | diff, `api:check` | oui |

### Contrôles exploratoires (spec temporaire, supprimée)
- `/vitrines` (visiteur), `/vitrine` (active, fermée, sans vitrine, non professionnel, 403), création et modification, à 360, 768, 1280 px, clair et sombre : aucun débordement, axe sans violation. Seules les cases à cocher sont sous 48 px ; leur ligne est touchable.
- À 200 % : aucun débordement ni mot coupé (titres, boutons, libellés, légendes, termes, paragraphes).
- Modification sans changement : aucun envoi. Numéro vidé : `phone: null`. « 00224 664-00-00-00 » : envoyé « 664-00-00-00 ». Double clic : un seul envoi.
- Erreurs serveur sur `phone` et `whatsapp` : focus sur le téléphone, saisie gardée.
- Horaires : noms accessibles inchangés (« Lundi, plage 1, ouverture »).
- Carte de fidélité encadrée (`/style`, build de démonstration) : motif lisible sur les quatre bords.

Non vérifié à la main : géolocalisation et coupure réseau du formulaire (code inchangé, suites existantes vertes), lecteur d'écran réel.

## 4. Problèmes
### [MAJEUR] 1. Le curseur saute en fin de champ quand on corrige le début d'un numéro
- **Où :** frontend/src/lib/phone.ts:6-7 ; frontend/src/components/ui/PhoneField.tsx:21
- **Observé :** les séparateurs de tête sont retirés à chaque frappe, avec ou sans indicatif. Dans « 622 12 34 56 », curseur après « 622 », trois retours arrière : l'espace de tête est retirée, la valeur est réécrite et le curseur passe à la fin. Taper « 664 » donne « 12 34 56664 ». Le champ de connexion est touché aussi. L'ancienne expression ne modifiait rien sans indicatif.
- **Attendu :** « 664 12 34 56 » ; ne retirer les séparateurs que lorsqu'un indicatif vient d'être retiré.
- **Reproduire :** `/vitrine/modifier` ou `/connexion`, suivre les étapes ci-dessus (reproduit dans Chromium).

### [MAJEUR] 2. Parcours « chargement, erreur puis suppression du compte » intermittent
- **Où :** frontend/e2e/connexion-profil-maquette.spec.ts:145 (fonction `check`, ligne 63)
- **Observé :** un échec sur la première exécution complète : `target-size: button[aria-label="Déconnecter Firefox"]` au contrôle `profil-erreur-360`. Vert ensuite (suite complète, 15 puis 6 répétitions). Cause probable, non prouvée : la liste des appareils arrive après la mesure de la hauteur de page, et le bouton passe sous la barre de navigation.
- **Attendu :** attendre la liste des appareils avant `check`.
- **Reproduire :** `npx playwright test --workers=5` (intermittent).

### [MINEUR] 1. À 200 %, le numéro saisi est tronqué
- **Où :** frontend/src/components/ui/PhoneField.tsx:28-36
- **Observé :** à 360 px, le champ prérempli montre « 6221234 » au lieu des neuf chiffres. Le handoff ne signale que l'exemple.
- **Attendu :** numéro visible en entier (indicatif ou marges réduits).
- **Reproduire :** `/vitrine/modifier`, police à 200 %.

### [MINEUR] 2. Numéro prérempli sans espaces, handoff inexact
- **Où :** frontend/src/features/shop/formModel.ts:66 ; docs/handoffs/FE-018-front.md:18
- **Observé :** le formulaire affiche « 622123456 » ; la fiche affiche « +224 622 12 34 56 ». Le handoff dit que la forme envoyée est « 622 12 34 56 » : c'est la saisie qui part, avec ou sans espaces (le serveur normalise).
- **Attendu :** préremplir avec la forme espacée et corriger la phrase.
- **Reproduire :** `/vitrine/modifier` d'une vitrine avec numéro.

### [MINEUR] 3. Deux présentations d'erreur dans le même formulaire
- **Où :** frontend/src/features/shop/ShopForm.tsx:38 (utilisé aux lignes 185, 220, 257)
- **Observé :** métiers, quartier et horaires affichent une erreur sans pictogramme ; les champs `TextField` en ont un.
- **Attendu :** pictogramme et texte partout (design system §3).
- **Reproduire :** `/vitrine/modifier`, mettre une fermeture avant l'ouverture, « Enregistrer ».

### [MINEUR] 4. Fiche d'écran absente
- **Où :** docs/handoffs/FE-018-front.md
- **Observé :** pas de fiche d'écran (skill boutik224-ux-ecrans), déjà relevé à FE-017.
- **Attendu :** une fiche pour `/vitrine` et son formulaire.
- **Reproduire :** lire le handoff.

## 5. Tâches de suivi proposées
- Corriger MAJEUR 1 (avec un test de saisie au milieu du champ) et MAJEUR 2, de préférence avant le merge.
- MINEUR 1 à 4 dans une tâche de finition.
- Hors périmètre : à 200 %, les libellés « Accueil » et « Mes cartes » de la barre basse se touchent ; mettre à jour les dépendances de test signalées par `npm audit`.

## 6. Contre-revue (b8006fb)

Diff examiné : `git diff 8abe826..b8006fb`.

### TDD
`5a575cf` (tests) précède `b8006fb` (correctif). Rouge rejoué sur 5a575cf (dossiers shop, ui, lib) : 3 échecs, 399 réussites (curseur, préremplissage groupé, `stripPrefix`). Le rouge Playwright (numéro à 200 %) n'a pas été rejoué.

### Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| `npm run lint`, `typecheck`, `api:check` | verts |
| `npm run test:cov` | 1243 verts (66 fichiers) ; lignes 99,08 %, branches 92,59 % |
| `npx playwright test --workers=5` | 214 verts |
| Parcours « chargement, erreur puis suppression », 30 répétitions, 6 processus | 30 verts |
| Parcours des deux maquettes, 5 répétitions, 8 processus | 220 verts |

### Constats de la première revue
| Constat | État | Vérification |
|---------|------|--------------|
| MAJEUR 1, curseur | corrigé | Chromium, `/vitrine/modifier` et `/connexion` : début effacé puis retapé (« 664 12 34 56 »), remplacé, milieu, fin : curseur en place. |
| MAJEUR 2, parcours intermittent | corrigé, aucun échec observé | répétitions ci-dessus. La cause n'avait pas été prouvée. |
| MINEUR 1, numéro tronqué à 200 % | corrigé à 360 px | téléphone et connexion : rien de coupé. À 320 px, hors des largeurs demandées, il manque 16 px. |
| MINEUR 2, préremplissage et handoff | corrigé | « 622 12 34 56 » ; sans changement, aucun envoi ; nom seul modifié, seul `name` part. |
| MINEUR 3, pictogramme d'erreur | corrigé | erreurs serveur métiers, quartier, horaires : focus sur le champ, `aria-describedby` vers le message, axe sans violation. |
| MINEUR 4, fiche d'écran | reste (MINEUR 1 ci-dessous) | |

Indicatif, tapé et collé (champ vide et par-dessus un numéro) : « +224-622… », « (+224) 622… », « +224 622… » et « 00224… » ne laissent pas d'indicatif ; un numéro étranger reste entier. La commune n'a pas de message d'erreur propre.

### Constats restants
#### [MINEUR] 1. Fiche d'écran incomplète
- **Où :** docs/handoffs/FE-018-front.md:6-15
- **Observé :** le tableau du §1 donne routes, présentation et états, pas le visiteur et son origine, l'action principale de chaque écran ni les champs de `openapi/schema.yml` affichés.
- **Attendu :** la fiche du skill boutik224-ux-ecrans.
- **Reproduire :** comparer avec « Avant de coder : la fiche d'écran » du skill.

#### [MINEUR] 2. Preuve rouge des corrections absente du handoff
- **Où :** docs/handoffs/FE-018-front.md, §5 et §6
- **Observé :** ni le commit 5a575cf ni ses échecs ne sont mentionnés.
- **Attendu :** commit et sortie des échecs.
- **Reproduire :** lire le handoff.
