# Rapport QA BE-062-a – front

**Date :** 2026-12-31
**Commit examiné :** 01479af (branche `feat/BE-062-a-metier-desactive-visible`, `origin/main` intégrée)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Libellés sur la vitrine, copie hors ligne comprise | 85aa90d | 7c82f79 | oui |
| Formulaire : métier, quartier, commune désactivés | e2b679d | c8d9265 (voir m4) | oui |
| Métier retiré, référentiel en retard | a5a6356 | c8d9265 (test ajouté après, déclaré) | non, prouvé par mutation |
| Stabilité des réponses retenues | 0f140b9 | sans objet | assertions inchangées |
| Parcours à 360 px et hors ligne | 9117363 | sans objet (e2e) | sans objet |

Preuve d'échec initiale présente et cohérente : **oui**, reproduite. Sources de `e2b679d`, `vitest run ShopRetired DeactivatedTrade` : 16 échecs, 9 verts, comme dans la passation §3.

## 2. Résultats automatiques
Conteneur `be062a-node` (Node 22) ; contrat et tests d'API dans `be062a-run`.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage` | 79 fichiers, 1515 tests verts ; 99,23 % des lignes, 94,74 % des branches |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `tsc --noEmit` | sans erreur |
| Sécurité (audits) | `npm audit --audit-level=high` | production : aucune haute ni critique (1 modérée). Avec le développement : 2 critiques, 2 hautes (vitest, tinypool, jsdom, parse5). `package.json` et verrou identiques à `origin/main` |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn`, `openapi-typescript` | schéma identique après fusion de `origin/main` ; client généré identique ; `test_trade_details.py` et `test_audience.py` : 52 verts |
| Bundle | `vite build`, `gzip -9` | JS 114,8 Ko + CSS 3,5 Ko, sous 200 Ko |
| Lighthouse | non exécuté | non mesuré |
| Playwright | `playwright test` (ports 4173 et 4174 libres sur le poste) | 261 verts |

Couleurs : une seule règle ajoutée, avec `var(--text-muted)`. Textes : tous dans `fr.json`. Stockage : la copie hors ligne n'ajoute que des codes et libellés de métiers, aucune donnée personnelle. Captures 360 px claires et sombres du métier désactivé relues : correctes. Pas de rendu en navigateur pour la commune et le quartier désactivés, ni de lecteur d'écran, ni d'appareil réel, ni d'API réelle.

### Mutations (copie hors du worktree, 18)
14 tuées : retirés toujours proposés, `saved` ou `selected` ignoré pour les métiers, `saved` ignoré pour les lieux, lieu toujours proposé, nom de repli, sans `heldAtOpen`, erreur ou mention retirée de `aria-describedby` (premier métier avec erreur, autres métiers, quartier, commune), `trade_details` non lu, borne de 10. 4 survivantes : voir m2.

### Essais exploratoires (copie hors du worktree, tous conformes sauf m5)
Erreur serveur sur `trades` avec le métier retiré en premier : `trades-error trades-retired`. Erreur sur un quartier retiré : `quartier-error place-retired`. Retrait, erreur 500, nouvel essai : le retrait repart. Plafond de 5 : le métier retiré n'est plus recochable une fois sa place prise. Enregistrement partiel puis second envoi : `trades` non renvoyé. Commune retirée, détour puis retour : quartier détenu reproposé, aucun envoi.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Affiché au public et au propriétaire | `DeactivatedTrade.test.tsx` ; `e2e/public-shop.spec.ts` ; `e2e/shop.spec.ts` | oui |
| Hors ligne, copies anciennes ou altérées | `DeactivatedTrade.test.tsx` (pas l'e2e, voir m3) | oui |
| Absence de `trade_details` | `DeactivatedTrade.test.tsx` ; `ShopRetired.test.tsx` | oui |
| Visible dans le formulaire, signalé, retirable | `ShopRetired.test.tsx` ; `e2e/shop.spec.ts` | oui |
| Non proposé aux autres | `ShopRetired.test.tsx` (« sans métier désactivé ») ; API BE-062 | oui |
| Recochable avant enregistrement, plus après | `ShopRetired.test.tsx` | oui (limite m5) |
| Compte dans les 5 | `ShopRetired.test.tsx` | oui |
| `trade_details` jamais envoyé | `ShopRetired.test.tsx` ; `e2e/shop.spec.ts` | oui |

Formulaire de création : aucun choix détenu à l'ouverture, le référentiel ne liste que les actifs ; aucun défaut propre à cette tâche relevé.

## 4. Problèmes
### [MINEUR] m1 : état de la commune et du quartier déduit d'un référentiel en cache
- **Où :** `frontend/src/features/shop/formChoices.ts:66-101`
- **Observé :** « désactivé » signifie « absent du référentiel chargé ». Gardé une heure par TanStack Query, plus le `max-age=3600` HTTP (davantage si la relecture échoue). Un quartier désactivé dans cet intervalle n'est pas signalé : le professionnel peut le remplacer et enregistrer sans savoir qu'il ne pourra pas le reprendre.
- **Attendu :** avertissement fondé sur l'état donné par la vitrine (`is_active`), comme pour les métiers.
- **Gravité :** mineure. La règle produit porte sur les métiers, qui ne sont pas touchés ; la désactivation d'un quartier est rare, la fenêtre courte, et une réactivation par l'équipe répare.
- **Reproduire :** ouvrir le formulaire avec un référentiel qui liste encore le quartier détenu : aucune mention.

### [MINEUR] m2 : quatre règles sans test qui les protège
- **Où :** `ShopForm.tsx` (premier métier), `formChoices.ts` (`mergeHeld`, `wanted`), `ShopDetails.tsx:36`
- **Observé :** restent verts (284 tests) : la mention retirée du premier métier quand il est désactivé (référentiel en retard) ; `mergeHeld` inversé (métier désactivé ou réactivé page ouverte) ; lieu désactivé sélectionné mais plus enregistré non proposé (rechoisi pendant l'envoi) ; libellé du référentiel préféré à celui de la vitrine (métier renommé).
- **Attendu :** un test par règle. Le code actuel est correct (le premier cas vérifié par essai).
- **Reproduire :** `describedProps('trades', noteId)` remplacé par `describedProps('trades')`, puis `npx vitest run ShopRetired DeactivatedTrade`.

### [MINEUR] m3 : l'e2e hors ligne ne vérifie pas les libellés
- **Où :** `frontend/e2e/public-shop.spec.ts:133-146`
- **Observé :** le libellé du métier désactivé est attendu avant la coupure, plus après ; la passation §2 le cite pour le hors ligne.
- **Attendu :** une attente sur « Teinturerie et blanchisserie » après le rechargement hors ligne. La règle reste couverte par le test de composant.

### [MINEUR] m4 : assertion changée dans le commit feat
- **Où :** `frontend/src/features/shop/ShopRetired.test.tsx:189-190`, commit c8d9265
- **Observé :** `'Port'` devient `'Port (désactivé)'` avec le code, sans que la passation §3 le dise. Le comportement retenu (quartier signalé sous une commune désactivée) est cohérent et décrit en §5.
- **Attendu :** changement de spécification dans un commit `test` distinct.
- **Reproduire :** `git show c8d9265 -- frontend/src/features/shop/ShopRetired.test.tsx`

### [MINEUR] m5 : retour sur le formulaire pendant un retrait en cours
- **Où :** `frontend/src/features/shop/ShopEditPage.tsx:27-30`
- **Observé :** retirer le métier, Enregistrer, revenir en arrière, rouvrir le formulaire avant la réponse et y saisir : après la réponse, le métier reste coché et « désactivé » alors que le serveur l'a retiré. Cocher alors un autre métier envoie `["couture","broderie","coiffure"]` ; le serveur le refuse (« Métier inconnu ou inactif »), et il faut décocher le métier pour enregistrer.
- **Attendu :** case décochée ou retirée après l'enregistrement.
- **Gravité :** mineure. Enchaînement rare, rien n'est rétabli côté serveur, et le formulaire périmé après un envoi en cours précède cette tâche.

## 5. Tâches de suivi proposées
- Backend puis front : `is_active` sur `quartier` et `commune` dans la réponse de la vitrine (m1).
- Ajouter les tests de m2 et l'attente hors ligne de m3.
- Hors tâche : mettre à jour vitest et jsdom (`npm audit`).
- Déployer l'API avant le front ; la consigne « ne désactiver aucun métier » (BE-062) vaut jusque-là.
- Restent ouverts côté API : `docs/qa/BE-062-a-backend.md` (assertion d'activation, `client.test.ts` instable, PATCH simultanés).
