# Rapport QA FE-009 – front

**Date :** 2026-12-23
**Commits examinés :** 862deff à c98ca52 (`feat/FE-009-cartes-fidelite`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 3

Fusion à attendre : la branche contient le BLOQUANT de `FE-007-front.md` (troisième revue).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Liste, détail, états, production, hors ligne | 862deff, 54a5392 | ebe957f | oui |

Preuve d'échec initiale présente et cohérente : oui (rejouée : 6 échecs, 902 verts, imports `./CardsPage` et `./cards` introuvables).

## 2. Résultats automatiques (worktree temporaire, Node 21.0.0)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 51 fichiers, 935 verts ; 98,95 % lignes, 93,72 % branches |
| Autre fuseau | `TZ=Asia/Tokyo npx vitest run` | 935 verts |
| Lint, format, typage | `npm run lint`, `npm run typecheck` | OK |
| Contrat | `npm run api:check` | OK, aucun diff |
| Build | `build`, `build:demo` | OK |
| Playwright | `npx playwright test` | 122 verts |
| Poids | JS initial gzip -9 ; proxy comptant les octets | 103,6 Ko ; `/` 202,3, `/shops/7` 201,8, `/cartes` 200,8 Ko |
| Audit | `npm audit` | 12 alertes (2 critiques, 2 hautes, outillage) ; `--omit=dev` : 1 modérée |
| Mutations manuelles (32, lot FE-007/008 compris) | vitest | voir MINEUR 3 ; Stryker non installé |
| Lighthouse | non installé | non lancé |

## 3. Couverture des critères d'acceptation
| Critère | Test / contrôle QA | OK |
|---------|--------------------|----|
| Aucun endpoint ni type d'API inventé | lecture, `api:check`, e2e sans appel `/api/` | oui |
| Aucune fausse carte en production | e2e ; mutant `DEMO` toujours actif tué par Playwright | oui |
| Chargement, vide, erreur, hors ligne | `CardsPage.test.tsx` | oui |
| 5, 10, 12 tampons, noms longs, récompense | tests, captures, QA (200 caractères, valeur négative) | oui |
| Clavier | QA : Entrée et Tab | partiel (MAJEUR 1) |
| Lecteur d'écran | arbre d'accessibilité lu ; axe | partiel (MAJEUR 1) |
| Animation et `prefers-reduced-motion` | QA : 0,2 s après 0,25 s ; `none` en mouvement réduit | oui |
| Hors ligne (démonstration) | QA : détail rechargé sans réseau, service worker actif | oui |
| Un seul motif par écran | e2e, captures | oui |
| Aucune donnée personnelle stockée | QA : `localStorage`, `sessionStorage`, IndexedDB vides | oui |

## 4. Problèmes

### [MAJEUR] 1. Le focus est perdu et rien n'est annoncé à l'ouverture du détail ni au retour
- **Où :** `frontend/src/features/loyalty/CardDetail.tsx:22-24`, `CardList.tsx`.
- **Observé :** Entrée sur une ligne : `document.activeElement` devient `BODY`, le titre du document reste « Boutik224 ». Retour : `BODY` aussi ; la ligne d'origine ne reprend pas le focus. Aucune région d'annonce.
- **Attendu :** focus sur le titre du détail ; au retour, sur la ligne (ou le bouton) d'origine.
- **Reproduire :** `build:demo`, `/cartes`, focus sur « Cuisine de la voisine », Entrée, puis retour.

### [MAJEUR] 2. « Charger plus » est oublié au retour, et le focus tombe au dernier chargement
- **Où :** `CardList.tsx:69` (`useState(1)`), `:127-136`.
- **Observé (26 cartes) :** après deux chargements (25 lignes), ouvrir la 21e puis « Toutes mes cartes » : 10 lignes. Quand le bouton disparaît, le focus passe sur `BODY`.
- **Attendu :** conserver le nombre de pages ; déplacer le focus sur la première ligne ajoutée.
- **Reproduire :** test de composant avec `source` de 26 cartes.

### [MAJEUR] 3. Node 22 non vérifié
`frontend/package.json` (`engines`).

### [MINEUR] 1. Titre du document inchangé
`/cartes` et le détail gardent « Boutik224 ».

### [MINEUR] 2. Écrans très petits ou couchés
« Voir la carte » passe sous la navigation à 320 x 568 (bas 535 px, navigation 495 px) et à 640 x 360 (487 px contre 287 px, aucun tampon visible). Correct à 360 x 640.

### [MINEUR] 3. Gardes sans test (mutants survivants)
`networkMode: 'always'` (`CardsPage.tsx`, survit aussi à Playwright) ; `justStamped` (`LoyaltyCard.tsx` : toute carte animerait son dernier tampon) ; borne des tampons d'une ligne (`CardList.tsx`) ; remontée en haut du détail (`CardDetail.tsx:23`). L'ordre « complète d'abord » est un mutant équivalent.

## 5. Avis visuel
Écran signature réussi : cadre à motif, tampons or cochés et lisibles, récompense en aplat, cases à venir numérotées avec le cadeau, clair et sombre tenus, deux colonnes équilibrées à 1280 px. Goût : « Données de démonstration » collé à « Dernier passage » dans le détail ; en production, « arrivent bientôt » puis « Bientôt disponible » se répètent. La version de production ne montre aucune carte : valider le visuel avec `build:demo`.

## 6. Non vérifié
Node 22, vrai téléphone, vraie 3G, Firefox, Safari, lecteur d'écran réel, plein soleil, Lighthouse, fluidité de l'animation sur appareil d'entrée de gamme.

## 7. Tâches de suivi
1. Gestion du focus et du titre ; état de la liste au retour.
2. Tests des gardes du MINEUR 3.
3. (BE) Endpoint « mes cartes » (handoff §7).

---

# Seconde revue (confirmation)

**Date :** 2026-12-23
**Commits examinés :** c242b65 à aa02190
**VERDICT : APPROUVÉ** (confirmé ; fusion non bloquée par FE-007)
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 2

## Réserves de la première revue
| Réserve | État | Contrôle QA |
|---------|------|-------------|
| MAJEUR 1, focus et annonce | levée | démonstration, clavier : focus sur le `h1` ; retour par le lien et par le bouton précédent : même carte, même hauteur (360 x 740, 320 x 568, 640 x 360, 1280 x 800) ; suivant puis retour conforme. Annonce réelle non vérifiée (pas de lecteur d'écran) |
| MAJEUR 2, « Charger plus » | levée | tests de composant ; mutants `useState(1)` et focus tués (la démonstration n'a que 4 cartes) |
| MINEUR 1, titre du document | levée | observé dans le navigateur, mutants tués |
| MINEUR 2, écrans bas | levée | Playwright 320 x 568 et 640 x 360 |
| MINEUR 3, gardes | levée | tests ajoutés |
| MAJEUR 3, Node 22 | **non levée** | |

## Problèmes
### [MAJEUR] 1. Node 22 non vérifié (reprise)

### [MINEUR] 1. Hauteur non testée depuis la grande carte
`frontend/src/features/loyalty/CardList.tsx:146` : retirer `onClick={open}` laisse vitest vert.

### [MINEUR] 2. Arrivée par la navigation au milieu de la liste
Le défilement de l'écran précédent est conservé (comportement antérieur, sans remise en haut) : après avoir défilé ailleurs, « Cartes » peut ouvrir avec « Mes cartes » et « Voir la carte » hors de la fenêtre. Voir `FE-007-front.md`, quatrième revue, MINEUR 4.
