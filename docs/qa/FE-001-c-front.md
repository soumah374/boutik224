# Rapport QA FE-001-c – frontend

**Date :** 2026-12-25 (contre-revue)
**Commit examiné :** `376151e` (branche `fix/FE-001-c-code-acces-refuse`, `git diff origin/main...HEAD`,
BE-025 et FE-022 intégrés)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 4

Le BLOQUANT et la garde sans test de la première revue (commit `3bd784a`) sont corrigés et vérifiés.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Renouvellement sur `invalid_token` | `f0fd782` | `3bd784a` | oui |
| Déconnexion de cet appareil sans « session expirée » | `4924345` | `463c565` | oui |
| Réalisations (FE-022) alignées sur le code réel | `376151e` (tests seuls) | sans objet | oui |

Preuve d'échec initiale présente et cohérente : oui. Le premier rouge a été rejoué à la première
revue (16 échecs sur 65 dans `client.test.ts`). Le second a été vérifié par mutation et par ma preuve,
pas en rejouant le commit `4924345`.

Mutations manuelles sur `features/profile` et `api/client.test.ts` (stryker non lancé) :
| Mutation | Résultat |
|----------|----------|
| garde `tokens.getAccess() === usedToken` retirée | 1 échec (401 après un renouvellement réussi) |
| liste des appareils toujours relue | 1 échec (déconnecter cet appareil) |
| liste jamais relue | 2 échecs (autre appareil, 404) |
| condition `&& !error` retirée | **aucun échec** (MINEUR 3) |

## 2. Résultats automatiques
Node 21.0.0 (le projet demande Node 22, absent de la machine), dans une copie de `HEAD` hors du
worktree.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage --maxWorkers=3` | 1372/1372, lignes 99,24 %, branches 94,49 % |
| Preuve de la première revue | `vitest run src/qa` | passe (échouait sur `3bd784a`) |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Sécurité | `npm audit --audit-level=high` (première revue, `package.json` inchangé par la branche) | 2 high, 2 critical, outils de test (MAJEUR 1) |
| Contrat OpenAPI | génération comparée à `schema.d.ts` | à jour |
| Bundle | JS + CSS de `index.html` en gzip | 114,0 Ko ; Lighthouse non lancé |
| Playwright | copie temporaire, ports 4330/4331, 2 processus | 244/244 |

### Parcours contre un vrai backend
Pile jetable (`qa-fe001c2-*`, code backend de `HEAD`, accès de 8 s), Chromium, build de production,
supprimée après les essais.

| Parcours | Observé | OK |
|----------|---------|----|
| Déconnecter cet appareil, accès valide | `DELETE` 204, `/connexion` sans message, aucun refresh | oui |
| Déconnecter cet appareil, accès expiré | 1 refresh, `DELETE` rejoué 204, sans message | oui |
| Déconnecter un autre appareil | 204 puis liste relue | oui |
| Se déconnecter, accès valide / expiré | 204 (après 1 refresh si expiré), accueil | oui |
| Supprimer le compte, accès valide / expiré | 204 (après 1 refresh si expiré), accueil, aucune lecture ensuite | oui |
| Réalisations : légende, ordre, retrait, accès expiré | 1 refresh, écriture rejouée une fois | oui |
| Réalisations : retrait, session révoquée ailleurs | 1 refresh refusé, `/connexion` avec le message, pas de boucle | oui |
| Deux onglets, écritures simultanées | 2 refresh en série, deux écritures réussies | oui |
| Réponse du refresh perdue | 2 envois, session reprise | oui |
| Appareil révoqué ailleurs, deux onglets | 1 seul refresh refusé | oui |
| Lecture en cours pendant la déconnexion de cet appareil | « session expirée » | non (MAJEUR 2) |

Première revue, toujours valable (code d'authentification inchangé) : `401 invalid_token` pour un
accès expiré, forgé, illisible, révoqué, d'un compte désactivé, ou un refresh utilisé comme accès.
Les erreurs `invalid_token` créées par le client (`sessionGone`) ne sont pas prises pour un accès
expiré.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| 401 `invalid_token` / `not_authenticated` : un renouvellement, demande rejouée | `codes 401 du contrat`, `rafraîchissement de session` | oui |
| Codes vérifiés contre le schéma généré | `codes 401 du contrat > sont bien trouvés` | oui |
| `token_not_valid` disparaît du front | aucune occurrence à la première revue ; FE-022 aligné par `376151e` | oui |

## 4. Problèmes

### [MAJEUR 1] Dépendances de développement vulnérables (antérieur à la tâche)
- **Où :** `frontend/package.json` : `vitest` et `tinypool` (critical), `jsdom` et `parse5` (high).
- **Attendu :** tâche de montée de version. Rien n'est embarqué en production.

### [MAJEUR 2] Une lecture en cours peut encore faire annoncer une session expirée
- **Où :** `frontend/src/features/profile/DevicesSection.tsx:63` (`endSession` attend la réponse du
  `DELETE`).
- **Observé :** si une autre lecture (consentements, profil, « Charger plus ») atteint le serveur après
  la révocation et répond 401 avant la réponse du `DELETE`, le client tente un refresh, refusé, et la
  page de connexion affiche « Votre session a expiré ».
- **Attendu :** pas de message après une déconnexion volontaire.
- **Reproduire :** dans Chromium, retenir `GET /me/consents/` jusqu'à ce que le serveur ait traité le
  `DELETE`, puis retarder la réponse du `DELETE` de 4 s. L'ordre a été forcé ; la fenêtre naturelle
  est étroite (réseau lent, clic avant la fin du chargement de la page).
- **Piste :** effacer le message dans le `onSuccess` défini au niveau du hook, ou signaler au client
  qu'une déconnexion volontaire est en cours.

### [MINEUR] 1. Test du contrat lié à la rédaction de la description
`client.test.ts`, `codes 401 du contrat`. Une reformulation fait échouer le test, sans faux positif.

### [MINEUR] 2. Onglet voisin fermé sans message (antérieur)
Session révoquée avec deux onglets : un onglet arrive sur `/connexion` sans explication.

### [MINEUR] 3. Échec de la déconnexion de cet appareil non testé
`devicesApi.ts`, condition `&& !error` : la retirer ne fait échouer aucun test.

### [MINEUR] 4. Chiffre du premier handoff
24 échecs annoncés en rouge, 23 à la relance.

## 5. Tâches de suivi proposées
- Montée de version de `vitest` et `jsdom` (MAJEUR 1).
- Message d'expiration pendant une déconnexion volontaire avec lecture en cours (MAJEUR 2), avec le
  test du `DELETE` en échec (MINEUR 3).

## 6. Non vérifié
- Node 22, Lighthouse, stryker, schemathesis, tests backend (backend non modifié par la branche).
- Navigateur sans Web Locks, Safari et Firefox, veille ou horloge réglée, réseau mobile réel,
  refus 429 du refresh contre le vrai backend.
- Ajout d'une réalisation (envoi de photo) contre le vrai backend : pas de stockage S3 dans la pile
  d'essai. Réponse du `DELETE` de l'appareil courant perdue : non essayée.
- Déploiement derrière le proxy de production.

## Historique
Première revue (`3bd784a`) : REJETÉ, 1 BLOQUANT (déconnecter « cet appareil » relisait la liste avec
l'accès révoqué et affichait « Votre session a expiré »), 1 garde sans test. Corrigés par `463c565` et
`4924345`.
