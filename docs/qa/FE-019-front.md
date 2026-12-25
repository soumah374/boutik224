# Rapport QA FE-019 – front

**Date :** 2026-12-25
**Commit examiné :** d657db4 (base 88b99c4)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 6

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Motif de la photo | 9b3b40a | d657db4 | oui |
| « Ma vitrine » sur la fiche du modèle | 9b3b40a | d657db4 | oui |
| « Vitrine » en démonstration | 9b3b40a | d657db4 | oui |
| Libellés courts « Modifier » / « Vue publique » | d657db4 | d657db4 | non (déclaré au handoff, voir 4) |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur 9b3b40a (`vitest run src/features/shop src/components`) : 5 échecs, 392 réussites, `PhotoMotif` introuvable.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 1250/1250 ; lignes 99,09 %, branches 92,51 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Client d'API | `npm run api:check` | à jour |
| Audits | `npm audit --omit=dev` | 1 modérée ; les « high/critical » de `npm audit` sont en développement (dépendances inchangées) |
| Bundle | gzip du build | JS initial 112 Ko, CSS 3,3 Ko |
| Lighthouse | | non lancé |
| Playwright | `npx playwright test --workers=5` | 216/216 |
| Mutations manuelles | 5 sur `ShopPage` / `OwnerBar` | 4 détectées, 1 survivante (note, voir 4) |

Node 21.0.0 sur la machine (Node 22 attendu), charge élevée pendant la revue.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Motif du modèle, or sur marque | `PhotoMotif.test.tsx` | oui |
| « Ma vitrine » aux cotes, statut, barre | `ShopDesign.test.tsx`, `e2e/vitrine-maquette.spec.ts` (360, 1280) | oui |
| Démonstration : vitrine d'exemple pour un client | `AppShell.test.tsx` | oui (vérifié aussi sur les deux builds, trois rôles) |
| Rien d'inventé en production, aucun endpoint ni dépendance | build inspecté, `package.json` inchangé | oui |
| 360/768/1280, clair/sombre, 200 % comme FE-018 | `e2e/vitrine-gestion-maquette.spec.ts` | **non** à 200 % |

Vitrine publique : aucune régression constatée (`ShopDetails` reprend le contenu à l'identique ; tests et parcours verts).

## 4. Problèmes
### [BLOQUANT] À 200 %, les libellés de la nouvelle barre sortent de leurs boutons
- **Où :** `frontend/src/features/shop-public/OwnerBar.tsx:13-28`, `PublicShop.module.css:214-227`
- **Observé :** à 360 px, texte à 200 %, « Modifier » fait 154 px dans un bouton de 138 px (« Vue publique » : 157 px). Le mot déborde des deux côtés, le crayon sort du bouton et l'œil du voisin recouvre la fin de « Modifier ». Même chose à 320 px ; léger débordement dès 175 % (147 et 150 px pour 143).
- **Attendu :** libellés entiers dans leur bouton (critère « 200 % : mêmes exigences que FE-018 »), par exemple un bouton par ligne quand la place manque.
- **Reproduire :** ouvrir `/vitrine` (vitrine active) à 360 x 740, `document.documentElement.style.fontSize = '200%'`, comparer `scrollWidth` et `clientWidth` des liens de `[data-contact-bar]`.
- **Pourquoi les parcours restent verts :** `overflow()` (`e2e/helpers.ts:22`) ne regarde que `main`, `header` et `nav` ; la barre est portée hors de `main`. À ajouter au test rouge du correctif.

### [MAJEUR] Vitrine fermée ou suspendue annoncée « Ouvert maintenant »
- **Où :** `frontend/src/features/shop-public/ShopDetails.tsx:87` (`ShopStatus` sans égard au statut), `features/shop/ShopPage.tsx:61`
- **Observé :** « Fermée » puis, juste dessous, « Ouvert maintenant · 24 h sur 24 » ; de même avec « Suspendue ». L'ancienne page ne montrait que les horaires de la semaine.
- **Attendu :** pas d'état d'ouverture quand la vitrine est fermée ou suspendue.
- **Reproduire :** simuler `shops/mine` avec `status: "closed"` et des horaires, ouvrir `/vitrine`.

### [MINEUR] Valeurs écartées par `parseShop` sans que le propriétaire le sache
- **Où :** `features/shop/ShopPage.tsx:33-41` et `:51`
- **Observé :** métier absent de `ref/trades` (désactivé, ou référentiel en échec) : aucun métier affiché et rien dans « Non renseigné » (l'ancienne page montrait le code). Numéro hors `+224XXXXXXXXX` : « Aucun numéro de contact renseigné ». Position hors Guinée : section absente. Les deux derniers cas sont théoriques, le serveur normalise.
- **Reproduire :** `trades: ["tissage"]`, puis `phone: "622123456"` avec `whatsapp_url: null`.

### [MINEUR] « Retour » sans effet après une modification
- **Où :** `features/shop/ShopEditPage.tsx:38` (`replace: true`) et le « Retour » désormais présent sur « Ma vitrine »
- **Observé :** `/vitrine` → Modifier → Enregistrer → Retour : on reste sur `/vitrine` (deux entrées identiques dans l'historique), seul le message disparaît.

### [MINEUR] Note des vitrines non actives fausse et non testée
- **Où :** `features/shop/ShopPage.tsx:75`
- **Observé :** une vitrine fermée ou suspendue lit « Les photos et l'activation de la vitrine arrivent bientôt » (texte déjà là avant). Remplacer la condition par `shop.photosLater` seul ne fait échouer aucun test.

### [MINEUR] Statut inconnu affiché comme clé technique
- **Où :** `features/shop/ShopPage.tsx:61` (comportement antérieur) : `status: "archived"` affiche `shop.status.archived`.

### [MINEUR] Libellés courts écrits avant leurs tests
- Écart de TDD limité à deux libellés, déclaré au handoff, couvert ensuite par `ShopDesign.test.tsx` et le parcours (hauteur 48 px) : non bloquant.

### [MINEUR] Handoff sans résultats de vérification
- **Où :** `docs/handoffs/FE-019-front.md` : ni résultats des tests, lint, typage, Playwright, ni taille du bundle ; 200 % non mentionné. Le reste, vérifié, est exact.

## 5. Tâches de suivi proposées
- Barre de contact publique : « WhatsApp » déborde aussi à 200 % (157 px pour 138), sur `/shops/:id` et la démonstration. Antérieur à FE-019, non compté ; à corriger avec le bloquant, la feuille de style étant commune.
- Étendre `overflow()` à la zone des actions collées en bas.

Non compté : motif de la photo, dont l'or sur lavande en sombre (choix de l'utilisateur).

---

## 6. Contre-revue (566af7f, 8ca5d67)

**Date :** 2026-12-25 · **Commit examiné :** 8ca5d67
**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 4

Ce verdict remplace celui de l'en-tête.

### Contrôles rejoués
| Vérification | Résultat |
|--------------|----------|
| `npm run test:cov` | 1255/1255 ; lignes 99,09 %, branches 92,55 % |
| `lint`, `typecheck`, `api:check` | OK |
| `npx playwright test --workers=5` | 218/218 |
| Preuve rouge sur 566af7f | 3 échecs unitaires et 2 parcours, conforme au handoff |
| Test 200 % corrigé, avec l'ancienne feuille de style | échoue toujours (320 et 360 px) |
| Barre mesurée | `/vitrine`, `/shops/:id`, démonstration ; 12 formats de 320 à 1280 px dont téléphone couché ; police 16, 24, 28, 32 px |

L'ordre test puis correctif est respecté. La retouche du parcours dans le commit de correctif est déclarée et vérifiée.

### Points de la première revue
| Constat | État |
|---------|------|
| Bloquant : barre à 200 % sur téléphone | Corrigé : libellés entiers à 320 et 360 px, « WhatsApp » public compris. À 100 % : pictogrammes et hauteur inchangés |
| Majeur : « Ouvert maintenant » sur vitrine fermée ou suspendue | Corrigé et testé ; vitrine publique inchangée |
| Mineur 1 : valeurs écartées en silence | Métier inconnu et numéro illisible traités. Restent : position invalide ; référentiel des métiers en échec (aucun métier, sans message) |
| Mineur 2 : « Retour » en deux appuis | Non corrigé, documenté |
| Mineurs 3, 4, 6 : note, statut inconnu, handoff | Corrigés |
| Mineur 5 : TDD des libellés | Déclaré |

### [MAJEUR] De 768 à environ 900 px à 175 % et plus, la boîte flottante sort par la gauche
Ce défaut existait dès d657db4 et ma première revue l'a manqué.
- **Où :** `frontend/src/components/layout/AppShell.module.css`, `.bottom:has([data-contact-bar])` (`width: 27.5rem`).
- **Observé :** à 768 px et police 32 px, la boîte fait 880 px : bord gauche du premier bouton à -135 px, crayon (ou téléphone) presque hors écran. De même à 800 px (-103) et en 812 x 375 couché (-99). Les mots restent entiers et les boutons utilisables.
- **Attendu :** boîte contenue dans l'écran, par exemple `width: min(27.5rem, calc(100vw - 3rem))`.
- **Reproduire :** `/vitrine` à 768 x 900, police du navigateur à 32 px.
- **Pourquoi non bloquant :** règle de la coquille antérieure à FE-019 (même mesure, -135 px, sur la base 88b99c4 pour la vitrine publique), aucun texte perdu. FE-019 l'étend seulement à « Ma vitrine ». Aucun parcours ne couvre 768 px à 200 %.

### [MINEUR] restants
1. « Retour » en deux appuis après modification (documenté).
2. Position invalide, ou référentiel des métiers injoignable : rien n'est signalé au propriétaire.
3. À 360 px et 200 %, « Vue publique » (sans marge intérieure) touche le bord de son bouton. À 320 px, les deux zones collées en bas prennent environ la moitié de la hauteur.
4. `/shops/demo-aissatou` à 320 px et 200 % : 33 px de débordement horizontal (titre « Avis de démonstration »), démonstration seule, antérieur (49 px sur la base).

### Tâche de suivi proposée
- Borner la largeur de la boîte flottante, avec un parcours à 768 px et 200 % ; y joindre le titre de démonstration à 320 px.
