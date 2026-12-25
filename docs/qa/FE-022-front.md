# Rapport QA FE-022 – front

**Date :** 2026-12-25 (contre-revue)
**Commit examiné :** 547d76f (diff `origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 6

La première revue (7b2c3cf : REJETÉ, 3 BLOQUANT, 3 MAJEUR, 7 MINEUR) est reprise en annexe. Tous ses points sont corrigés.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|--------------|-------------|-----------------|----------------|
| Écran de gestion | 82f09b9 | 4c42fad | oui |
| Défauts de la première revue | ee0ec5d | aa86b0c | oui |

Rouge de ee0ec5d rejoué (copie par `git archive`) : `16 failed | 31 passed (47)`. Preuve présente dans le handoff : oui.

aa86b0c modifie aussi des tests : les quatre « session perdue » (code `token_not_valid` au lieu de `invalid_token`, vrai rafraîchissement) et l'assertion des annonces (zone `status` la plus proche). Le handoff l'explique pour les premiers ; les mutations ci-dessous montrent que les assertions mordent toujours.

## 2. Résultats automatiques
Node 22.24.0, machine chargée.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage --maxWorkers=3` | 1367 passés, 72 fichiers ; lignes 99,22 %, branches 94,53 % |
| Lint, typage, contrat | `npm run lint`, `typecheck`, `api:check` | OK |
| Audits | première revue ; `package.json` inchangé depuis | 1 modérée en production ; 2 hautes et 2 critiques avec le développement |
| Bundle | `npm run build` | JS initial 113,5 Ko gzip + CSS 3,5 Ko ; page 5,2 Ko, absente de `sw.js` |
| Playwright | `playwright test --workers=3` | 244 passés ; ports 4173 et 4174 libres après coup |
| Mutations (manuelles, sur copie) | 25 mutations du code de la page | 24 tuées, 1 survivante (n6) |

Le test instable annoncé dans `src/api/client.test.ts` (non modifié ici) est passé lors de cette exécution ; son instabilité n'a pas été examinée.

## 3. Couverture des critères d'acceptation
Le tableau critère vers test du handoff a été relu. Tous les critères sont couverts.

| Critère | OK |
|---------|----|
| Envoyer, légender, ajouter, limite de 30 | oui |
| Légende corrigée, telle que gardée | oui |
| Ordre au clavier, un seul envoi | oui |
| Retirer après confirmation | oui |
| Panne, session perdue, liste changée, sans doublon | oui (réserves n1, n3, n6) |
| Vitrine fermée, suspendue, absente | oui |
| « Ma vitrine » et page publique à jour | oui |

## 4. Problèmes restants (tous MINEUR)
Scénarios : `qa_scratch/fe-022-v2/a.test.tsx` et `b.test.tsx` (14 passés ; les observations ci-dessous sont dans leurs sorties). Pour les rejouer, copier le dossier dans `frontend/src/qa_scratch/`, puis `npx vitest run -c src/qa_scratch/v.config.mjs`.

- **n1.** `AddRealization.tsx` (alerte `add.error`) : après `realization_limit` puis un retrait, « Il n'y a plus de place : cette photo n'a pas été ajoutée. » reste affiché alors qu'une place est libre. Attendu : message effacé ou remplacé. (Q5)
- **n2.** `RealizationItem.tsx` (`isItemGone`) : légende vidée sur une réalisation retirée ailleurs, le message dit « «  » n'a pas été enregistré ». Attendu : formulation sans citation vide. (Q4)
- **n3.** `GalleryManager.tsx` (carte d'ordre) : retrait pendant l'envoi de l'ordre puis `invalid_order`, le message demande d'enregistrer de nouveau alors qu'il n'y a plus de bouton. (R1)
- **n4.** `AddRealization.tsx` (`onReset`) : galerie pleine, « Changer de photo » fait disparaître l'envoi et le focus tombe sur `body`. (R3)
- **n5.** `AddRealization.tsx` (`restart(true)`) : après `media_already_used`, l'ancienne légende est préremplie pour la photo suivante, qui est une autre réalisation. Elle est visible et modifiable. (R5)
- **n6.** `useGallery.ts` (`networkMode: 'always'`) : aucun test d'écriture hors ligne ; retirer ce réglage ne fait rien échouer, alors que le handoff l'annonce.

## 5. Vérifié sans défaut
- Q1 à Q3 adaptés : pendant l'envoi, déplacements et annulation inactifs, un seul `PUT`, échec affiché, boutons réactivés.
- Session perdue : « Se reconnecter » mène à la connexion pour l'ordre, la légende, l'ajout et le retrait.
- Légende refusée ailleurs : message de la page, focus sur le titre ; un autre formulaire ouvert garde sa saisie.
- Ajout pendant l'enregistrement de l'ordre : reste à la fin ; légende en lecture seule pendant l'ajout ; message identique réannoncé.
- Page quittée pendant l'envoi d'une légende : aucune erreur.

## 6. Non vérifié
- Lighthouse mobile ; lecteur d'écran réel ; appareil réel et navigateurs autres que Chromium.
- Parcours contre le vrai backend, schemathesis ; Stryker (mutations manuelles seulement).
- Changement de session dans un autre onglet : relu dans le code (cache recréé par session), sans essai dédié.
- Captures d'écran non relues une à une cette fois ; les contrôles de débordement de l'e2e passent.

## 7. Tâches de suivi proposées
- Correctif groupé n1 à n6.
- Mise à jour des dépendances signalées par `npm audit`.

## Annexe : première revue (7b2c3cf, REJETÉ)
Problèmes tels que constatés alors ; tous corrigés dans aa86b0c. Preuves d'origine : `qa_scratch/fe-022/`.
Preuves : `qa_scratch/fe-022/a.test.tsx` (Q1 à Q8) et `b.test.tsx` (session perdue). Pour les rejouer, copier les trois fichiers dans `frontend/src/qa_scratch/` puis, dans `frontend/` :
`npx vitest run -c src/qa_scratch/v.config.mjs`
Résultat obtenu : 8 échecs (Q1 à Q5, et session perdue pour l'ordre, la légende et l'ajout), 4 passés.

#### [BLOQUANT] B1. Déplacer une photo pendant l'enregistrement de l'ordre casse l'enregistrement
- **Où :** `frontend/src/features/shop-realizations/GalleryManager.tsx:60` (`reorder.reset()` dans `move`), avec 69-77 et 120-135.
- **Observé :** les boutons « Monter » et « Descendre » restent actifs pendant le `PUT`, et `move` détache la mutation en cours. Trois effets reproduits :
  - Q1 : si le `PUT` échoue ensuite, aucun message d'erreur.
  - Q2 : « Enregistrer l'ordre » redevient actif, un second `PUT` part en parallèle du premier.
  - Q3 : « Annuler l'ordre » redevient actif. L'écran annonce « L'ordre enregistré est rétabli. », puis la réponse arrive et la liste passe à l'ordre annulé. L'annonce est fausse et le serveur a bien changé l'ordre.
- Le `onSuccess` passé à `mutate` n'est alors plus appelé : pas d'annonce « Ordre enregistré. », et le commentaire de la ligne 73 (« Un déplacement fait pendant l'envoi reste à enregistrer ») décrit un chemin qui ne s'exécute pas. Aucun test ne le couvre.
- **Attendu :** pendant l'envoi, ne pas réinitialiser la mutation (ou désactiver les déplacements) ; un seul envoi à la fois ; l'échec est toujours dit ; pas d'annulation d'un envoi déjà parti.
- **Reproduire :** `a.test.tsx`, Q1, Q2, Q3. Sur un réseau lent : Descendre, Enregistrer l'ordre, Descendre une autre photo, Annuler l'ordre.

#### [BLOQUANT] B2. Session perdue : « Se reconnecter » ne mène pas à la connexion
- **Où :** `GalleryManager.tsx:116` (`onRetry={reorder.reset}`), `AddRealization.tsx:86` (`onRetry={add.reset}`), `RealizationItem.tsx:63` (`onRetry={() => setProblem(undefined)}`).
- **Observé :** le bouton efface le message et lui-même. Pas de page de connexion, plus d'alerte, rien n'est envoyé. La session n'est fermée que si la personne refait ensuite la même action.
- **Attendu :** contrat de `RetryButton` (« Session perdue, elle mène à la connexion ») : relancer la demande, qui ferme la session sans renvoyer le jeton, comme le font `refetch` ailleurs.
- **Reproduire :** `b.test.tsx` : refresh coupé au-delà du délai de grâce, puis enregistrer l'ordre, une légende ou un ajout, puis « Se reconnecter ». Le test ajouté à `SessionCut.test.tsx` ne couvre que la lecture de la page, pas les écritures.
- Le retrait n'a pas ce bouton : la fenêtre affiche « il faut vous reconnecter » et un second « Retirer » mène à la connexion (voir m6).

#### [BLOQUANT] B3. Légende d'une réalisation retirée ailleurs : le message disparaît avec la saisie
- **Où :** `useGallery.ts:19` et 54-60 (relecture sur `not_found`), `RealizationItem.tsx:135` (le formulaire et son message vivent dans l'élément).
- **Observé :** le `PATCH` répond 404, la liste est relue, l'élément est démonté. La saisie et « Cette réalisation n'existe plus. » disparaissent aussitôt ; le focus tombe sur `body` ; aucune annonce.
- **Attendu :** critère « liste changée ailleurs : un message, rien de perdu sans le dire » ; message dans la zone de statut de la page et focus replacé.
- **Reproduire :** `a.test.tsx`, Q4.
- Même mécanique pour `invalid_transition` (vitrine fermée ailleurs) : la saisie disparaît, seul le bandeau « vitrine fermée » le signale.

#### [MAJEUR] M1. Galerie pleine puis libérée : formulaire d'ajout sans photo
- **Où :** `AddRealization.tsx:27` et 81-113 : `media` et la légende survivent au démontage de `ImageUploader` quand `full` devient vrai.
- **Observé :** après `realization_limit`, puis un retrait, l'écran montre « Choisir une photo » et, en dessous, la légende et « Ajouter à ma vitrine » avec l'ancienne photo, invisible. Pendant l'envoi d'une nouvelle photo, ce bouton ajoute encore l'ancienne.
- **Attendu :** soit l'aperçu de la photo gardée, soit un formulaire remis à zéro, avec un message.
- **Reproduire :** `a.test.tsx`, Q5.

#### [MAJEUR] M2. Codes d'erreur de l'API non testés
- **Où :** `ShopRealizationsPage.test.tsx` ; `useGallery.ts:52-53` jamais exécutées.
- **Observé :** aucun test pour `invalid_transition`, `media_not_ready`, `media_failed`, `media_not_found`, `not_owner`, ni `not_found` sur `PATCH`. Casser `isPhotoSpent` pour `media_failed`, ou la relecture de la vitrine sur `invalid_transition`, ne ferait échouer aucun test (lecture du code, mutation non exécutée).
- **Attendu :** un test par code documenté et par opération.

#### [MAJEUR] M3. Handoff incomplet
- **Où :** `docs/handoffs/FE-022-front.md`.
- **Observé :** ni sortie de l'échec initial, ni tableau critère vers test, ni résultats des contrôles.
- **Attendu :** ces trois éléments, comme dans le handoff BE-022.

#### [MINEUR]
- m1. `frontend/vite.config.ts:62` : `ShopRealizationsPage` manque dans `globIgnores` ; elle est préchargée chez tous les visiteurs, contrairement aux autres écrans professionnels.
- m2. `AddRealization.tsx:102-108` : la légende reste modifiable pendant l'envoi, puis est effacée à la réussite sans avoir été enregistrée (Q6).
- m3. `GalleryManager.tsx` (zone `notice`) : un message identique au précédent n'est pas réannoncé (deux ajouts de suite, deux déplacements vers la même position) (Q7).
- m4. `useGallery.ts:101-102` : un ajout terminé pendant le `PUT` se retrouve en tête à la réponse (`indexOf` vaut -1), sans « ordre non enregistré » ; le serveur le met à la fin ou refuse l'ordre (Q8, fenêtre étroite).
- m5. `useGallery.ts:19` : `not_found` sur `POST` ou `PUT` vise la vitrine, mais l'écran dit « Cette réalisation n'existe plus. ».
- m6. `GalleryManager.tsx` (fenêtre de retrait) : session perdue, le message demande de se reconnecter mais le seul bouton s'appelle « Retirer ».
- m7. `AddRealization.tsx` (`restart` sur `media_already_used`, `media_failed`, `media_not_found`) : la légende saisie est effacée et le focus tombe sur `body`.

