# Rapport QA FE-020 – front

**Date :** 2026-12-25
**Commit examiné :** 8f66aa9 (feat/BE-020-b-description-vitrine, au-dessus de origin/main e6b15f3)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Formulaire, fiche, « Ma vitrine », lecture bornée | 04ea52a | 53bdcaf | oui |
| Parcours Playwright, mots longs (`overflow-wrap`) | 53bdcaf | 53bdcaf | non (ajoutés après, déclaré au handoff) |

Preuve d'échec initiale présente et cohérente : oui pour les 11 échecs, rejoués sur 04ea52a ; le nombre de réussites annoncé est inexact (voir ci-dessous). Seuls des parcours e2e ont été ajoutés après le rouge ; aucun test modifié.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 1265 verts ; 99,1 % des lignes, 92,42 % des branches |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Client généré | `npm run api:check` | à jour |
| Audits | `npm audit --audit-level=high` | 2 critiques et 2 hautes dans l'outillage (`vitest`, `jsdom` et dépendances), déjà sur `main` (dépendances inchangées) ; `--omit=dev` : 1 modérée |
| Bundle | build de Playwright | JS initial environ 112 Ko gzip |
| Lighthouse | | non lancé |
| Playwright | `npx playwright test --workers=4` | 222 verts |

Exécuté sous Node 21.0.0, alors que `.nvmrc` demande Node 22 (seule version absente de la machine).

### Vérifications exploratoires (build de production, API simulée)
- Fiche publique, « Ma vitrine » et formulaire à 360, 768 et 1280 px, clair et sombre, police à 100 % et 200 % : aucun débordement horizontal, aucune violation axe (WCAG 2.2 AA).
- 503 caractères : texte conservé, focus sur le champ, `aria-invalid` et message relié.
- `<b>` affiché tel quel, aucun élément `b` créé.
- Copie hors ligne : description enregistrée en entier et réaffichée après coupure de l'API.
- Aucun texte d'exemple ajouté hors démonstration : la fiche n'affiche que la valeur de l'API.
- Mutations détectées (8 sur 8) : `null` au vidage, longueur en unités UTF-16, erreur serveur non rattachée, création sans description, lecture omise, borne à 100, manque non signalé, indice non relié.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Champ sous le nom, limite annoncée | `ShopEditPage.test` « description : texte sur plusieurs lignes… » | oui |
| Création et vidage | `ShopCreatePage.test` « envoie la description… », `ShopEditPage.test` « description vidée » | oui |
| Trop long signalé sans coupure, émojis | `ShopEditPage.test` « trop longue », « un émoji compte… » | oui |
| Erreur du serveur sous le champ | `ShopEditPage.test` « refusée par le serveur » | oui |
| Fiche publique : lignes gardées, pas de HTML, rien si vide | `PublicShopPage.test` (2 cas), e2e `vitrine-maquette` | oui |
| « Ma vitrine » et « Non renseigné » | `ShopDesign.test` | oui |
| Copie hors ligne | `publicShop.test` (`sanitize`, qui sert aussi à la copie), vérifié à la main | oui, indirectement |

## 4. Problèmes
### [MINEUR] Nombre de réussites inexact dans la preuve rouge
- **Où :** docs/handoffs/FE-020-front.md:15
- **Observé :** « 11 échecs, 242 réussites » pour cinq fichiers ; rejoué sur 04ea52a : 11 échecs, 162 réussites (173 tests).
- **Attendu :** le résultat réel de la commande.
- **Reproduire :** `git archive 04ea52a frontend openapi` puis `npx vitest run publicShop PublicShopPage ShopCreatePage ShopDesign ShopEditPage`.

### [MINEUR] Pas de test direct de la copie hors ligne avec description
- **Où :** frontend/src/features/shop-public/PublicShopPage.test.tsx
- **Observé :** aucun cas ne coupe le réseau et vérifie la description ; elle n'est couverte que par `sanitize`.
- **Attendu :** une assertion dans le cas hors ligne existant.

### [MINEUR] Version de Node différente de celle du projet
- **Où :** docs/handoffs/FE-020-front.md (résultats)
- **Observé :** contrôles exécutés sous Node 21 (développement et revue).
- **Attendu :** Node 22 ; la CI `frontend-ci-ok` doit être verte avant fusion.

## 5. Tâches de suivi proposées
- Assertion sur la description dans le test hors ligne.
- Mise à jour de `vitest` et `jsdom` (alertes d'audit préexistantes).
