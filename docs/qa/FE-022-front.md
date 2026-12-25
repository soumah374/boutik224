# Rapport QA FE-022 – front

**Date :** 2026-12-25
**Commit examiné :** 7b2c3cf (diff `feat/FE-016-page-en-chargement...HEAD`)
**VERDICT : REJETÉ**
BLOQUANT : 3 · MAJEUR : 3 · MINEUR : 7

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Écran de gestion (ajout, légende, ordre, retrait, états) | 82f09b9 | 4c42fad | oui |
| Photo non changeable pendant l'ajout | 4c42fad | 4c42fad | non (test écrit avec le code) |
| Photo refusée qui ne reprend pas le focus | 4c42fad | 4c42fad | non vérifiable (annoncé rouge avant correction) |

Rouge de 82f09b9 rejoué (copie par `git archive` hors du dépôt) : 4 fichiers en échec, `30 failed | 32 passed`, sur des assertions d'interface. Conforme.

Preuve d'échec initiale présente dans le handoff : **non** (voir M3).

## 2. Résultats automatiques
Node 22.24.0. Machine chargée (charge 30 à 40), une autre suite tournait en parallèle.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage --maxWorkers=3` | 1347 passés, 72 fichiers ; lignes 99,17 %, branches 94,32 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité (audits) | `npm audit --omit=dev` ; `npm audit --audit-level=high` | production : 1 modérée (i18next) ; avec le développement : 2 hautes, 2 critiques. `package.json` non modifié par la branche |
| Migrations | sans objet | |
| Contrat OpenAPI | `npm run api:check` | OK, aucun écart |
| Bundle | `npm run build` | JS initial 113,4 Ko gzip + CSS 3,5 Ko ; page 4,95 Ko à la demande, mais préchargée par le service worker (m1) |
| Lighthouse | non exécuté | |
| Playwright | `playwright test --workers=3` | 244 passés ; ports 4173 et 4174 libres après coup |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Ouvrir, envoyer, légender, ajouter, limite de 30 | « s'ouvre depuis Ma vitrine », « photo, légende, ajout », « 30 réalisations » | oui, réserve M1 |
| Corriger une légende, affichée telle que gardée | « se corrige ; celle du serveur s'affiche » | oui |
| Ordre au clavier, un seul envoi | « plusieurs déplacements, un seul envoi », e2e | non (B1) |
| Retirer après confirmation | « après confirmation », « Annuler ne retire rien » | oui |
| Panne, coupure, session perdue, liste changée : message, rien de perdu, sans doublon | partiels | non (B1, B2, B3) |
| Vitrine fermée, pas de vitrine | « vitrine fermée », « sans vitrine » | oui |
| « Ma vitrine » et page publique à jour | « montrent le changement » | oui |

## 4. Problèmes
Preuves : `qa_scratch/fe-022/a.test.tsx` (Q1 à Q8) et `b.test.tsx` (session perdue). Pour les rejouer, copier les trois fichiers dans `frontend/src/qa_scratch/` puis, dans `frontend/` :
`npx vitest run -c src/qa_scratch/v.config.mjs`
Résultat obtenu : 8 échecs (Q1 à Q5, et session perdue pour l'ordre, la légende et l'ajout), 4 passés.

### [BLOQUANT] B1. Déplacer une photo pendant l'enregistrement de l'ordre casse l'enregistrement
- **Où :** `frontend/src/features/shop-realizations/GalleryManager.tsx:60` (`reorder.reset()` dans `move`), avec 69-77 et 120-135.
- **Observé :** les boutons « Monter » et « Descendre » restent actifs pendant le `PUT`, et `move` détache la mutation en cours. Trois effets reproduits :
  - Q1 : si le `PUT` échoue ensuite, aucun message d'erreur.
  - Q2 : « Enregistrer l'ordre » redevient actif, un second `PUT` part en parallèle du premier.
  - Q3 : « Annuler l'ordre » redevient actif. L'écran annonce « L'ordre enregistré est rétabli. », puis la réponse arrive et la liste passe à l'ordre annulé. L'annonce est fausse et le serveur a bien changé l'ordre.
- Le `onSuccess` passé à `mutate` n'est alors plus appelé : pas d'annonce « Ordre enregistré. », et le commentaire de la ligne 73 (« Un déplacement fait pendant l'envoi reste à enregistrer ») décrit un chemin qui ne s'exécute pas. Aucun test ne le couvre.
- **Attendu :** pendant l'envoi, ne pas réinitialiser la mutation (ou désactiver les déplacements) ; un seul envoi à la fois ; l'échec est toujours dit ; pas d'annulation d'un envoi déjà parti.
- **Reproduire :** `a.test.tsx`, Q1, Q2, Q3. Sur un réseau lent : Descendre, Enregistrer l'ordre, Descendre une autre photo, Annuler l'ordre.

### [BLOQUANT] B2. Session perdue : « Se reconnecter » ne mène pas à la connexion
- **Où :** `GalleryManager.tsx:116` (`onRetry={reorder.reset}`), `AddRealization.tsx:86` (`onRetry={add.reset}`), `RealizationItem.tsx:63` (`onRetry={() => setProblem(undefined)}`).
- **Observé :** le bouton efface le message et lui-même. Pas de page de connexion, plus d'alerte, rien n'est envoyé. La session n'est fermée que si la personne refait ensuite la même action.
- **Attendu :** contrat de `RetryButton` (« Session perdue, elle mène à la connexion ») : relancer la demande, qui ferme la session sans renvoyer le jeton, comme le font `refetch` ailleurs.
- **Reproduire :** `b.test.tsx` : refresh coupé au-delà du délai de grâce, puis enregistrer l'ordre, une légende ou un ajout, puis « Se reconnecter ». Le test ajouté à `SessionCut.test.tsx` ne couvre que la lecture de la page, pas les écritures.
- Le retrait n'a pas ce bouton : la fenêtre affiche « il faut vous reconnecter » et un second « Retirer » mène à la connexion (voir m6).

### [BLOQUANT] B3. Légende d'une réalisation retirée ailleurs : le message disparaît avec la saisie
- **Où :** `useGallery.ts:19` et 54-60 (relecture sur `not_found`), `RealizationItem.tsx:135` (le formulaire et son message vivent dans l'élément).
- **Observé :** le `PATCH` répond 404, la liste est relue, l'élément est démonté. La saisie et « Cette réalisation n'existe plus. » disparaissent aussitôt ; le focus tombe sur `body` ; aucune annonce.
- **Attendu :** critère « liste changée ailleurs : un message, rien de perdu sans le dire » ; message dans la zone de statut de la page et focus replacé.
- **Reproduire :** `a.test.tsx`, Q4.
- Même mécanique pour `invalid_transition` (vitrine fermée ailleurs) : la saisie disparaît, seul le bandeau « vitrine fermée » le signale.

### [MAJEUR] M1. Galerie pleine puis libérée : formulaire d'ajout sans photo
- **Où :** `AddRealization.tsx:27` et 81-113 : `media` et la légende survivent au démontage de `ImageUploader` quand `full` devient vrai.
- **Observé :** après `realization_limit`, puis un retrait, l'écran montre « Choisir une photo » et, en dessous, la légende et « Ajouter à ma vitrine » avec l'ancienne photo, invisible. Pendant l'envoi d'une nouvelle photo, ce bouton ajoute encore l'ancienne.
- **Attendu :** soit l'aperçu de la photo gardée, soit un formulaire remis à zéro, avec un message.
- **Reproduire :** `a.test.tsx`, Q5.

### [MAJEUR] M2. Codes d'erreur de l'API non testés
- **Où :** `ShopRealizationsPage.test.tsx` ; `useGallery.ts:52-53` jamais exécutées.
- **Observé :** aucun test pour `invalid_transition`, `media_not_ready`, `media_failed`, `media_not_found`, `not_owner`, ni `not_found` sur `PATCH`. Casser `isPhotoSpent` pour `media_failed`, ou la relecture de la vitrine sur `invalid_transition`, ne ferait échouer aucun test (lecture du code, mutation non exécutée).
- **Attendu :** un test par code documenté et par opération.

### [MAJEUR] M3. Handoff incomplet
- **Où :** `docs/handoffs/FE-022-front.md`.
- **Observé :** ni sortie de l'échec initial, ni tableau critère vers test, ni résultats des contrôles.
- **Attendu :** ces trois éléments, comme dans le handoff BE-022.

### [MINEUR]
- m1. `frontend/vite.config.ts:62` : `ShopRealizationsPage` manque dans `globIgnores` ; elle est préchargée chez tous les visiteurs, contrairement aux autres écrans professionnels.
- m2. `AddRealization.tsx:102-108` : la légende reste modifiable pendant l'envoi, puis est effacée à la réussite sans avoir été enregistrée (Q6).
- m3. `GalleryManager.tsx` (zone `notice`) : un message identique au précédent n'est pas réannoncé (deux ajouts de suite, deux déplacements vers la même position) (Q7).
- m4. `useGallery.ts:101-102` : un ajout terminé pendant le `PUT` se retrouve en tête à la réponse (`indexOf` vaut -1), sans « ordre non enregistré » ; le serveur le met à la fin ou refuse l'ordre (Q8, fenêtre étroite).
- m5. `useGallery.ts:19` : `not_found` sur `POST` ou `PUT` vise la vitrine, mais l'écran dit « Cette réalisation n'existe plus. ».
- m6. `GalleryManager.tsx` (fenêtre de retrait) : session perdue, le message demande de se reconnecter mais le seul bouton s'appelle « Retirer ».
- m7. `AddRealization.tsx` (`restart` sur `media_already_used`, `media_failed`, `media_not_found`) : la légende saisie est effacée et le focus tombe sur `body`.

## 5. Vérifié sans défaut
- Rejeu d'un ajout après coupure : un seul élément.
- Légende rendue comme du texte (aucun `dangerouslySetInnerHTML`), celle du serveur affichée ; longueur comptée en caractères.
- Copie publique oubliée après écriture ; « Ma vitrine » à jour.
- Vitrine fermée : retrait seul.
- 320 et 360 px, thème sombre, police à 200 % : pas de débordement (e2e et captures relues).

## 6. Non vérifié
- Lighthouse mobile ; lecteur d'écran réel ; appareil réel et navigateurs autres que Chromium.
- Parcours contre le vrai backend (API simulée partout), schemathesis.
- Stryker : non lancé.
- Changement de session dans un autre onglet et page quittée en cours d'envoi : relus dans le code (cache recréé par session, envoi d'image interrompu au démontage), sans test exploratoire dédié.
- Vitrine suspendue : relue dans le code, sans essai dédié.
- FE-016, revue à part.

## 7. Tâches de suivi proposées
- Tests des codes d'erreur (M2) et complément du handoff (M3).
- Regrouper les MINEUR dans un correctif FE-022-a.
- Mise à jour des dépendances signalées par `npm audit`.
