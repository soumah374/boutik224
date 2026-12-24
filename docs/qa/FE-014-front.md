# Rapport QA FE-014 – front (QA et sécurité)

**Date :** 2026-12-24
**Commit examiné :** 291d4529d3196bcdad7c43f9933bebfe70c7dbde (`feat/FE-014-reprise-renouvellement`, depuis `origin/main` 9643ff8, inchangé au moment de la revue)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

L'approbation vaut pour le réglage serveur par défaut (60 s). Le risque 1, corrigé (MAJEUR 1), doit être accepté par le responsable du projet avant la fusion : la QA ne donne pas cet accord.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Reprise au sort inconnu | edbd5e0 | 1d2d4b8 | oui |
| Deux onglets, réserves BE-013-b | a473daa | 1d2d4b8 | oui |
| Parcours Playwright, session changée pendant l'attente du verrou | 47427c6 | après le code | non (déclaré) |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur des extractions (`git archive`).
- `edbd5e0` : 41 échecs, comme au handoff.
- `a473daa` : 46 échecs, dont les 4 annoncés. Le « 4 failed, 47 passed » du handoff a été obtenu contre un correctif non commité : ce chiffre n'est pas reproductible.
- Deux fichiers de `src/demo` et `src/features/home` ne se chargent pas dans ces extractions (elles n'ont pas `backend/`) : effet de ma méthode.
- Playwright sur `origin/main` avec le nouveau fichier : 4 échecs sur 5, comme annoncé.

Parcours écrits après le code : écart limité. Les règles qu'ils couvrent ont des tests unitaires antérieurs, et ils échouent bien sur `main`.

Tests existants modifiés : chaque changement suit le changement de règle. La protection au-delà du délai est gardée (les cas « après le délai » avancent l'horloge de 60 s puis exigent zéro envoi). Aucun `skip`.

## 2. Résultats automatiques
Node 21.0.0 (le projet demande 22 ou plus).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 59 fichiers, 1155 verts ; lignes 99,08 %, branches 94,49 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Contrat | `npm run api:check` | OK, aucun écart ; aucun changement backend ni schéma |
| Build / bundle | `npm run build` | `index` 111,58 Ko + `schemas` 40,33 Ko gzip |
| Audit | `npm audit --audit-level=high` | code 0 |
| Playwright | `CI=1 npx playwright test --workers=3` | 167 passed ; ports 4173/4174 libres avant et après |
| Serveur réel, tests | `pytest` grâce, API refresh, concurrence | 74 passed |
| Serveur réel, bout en bout | vrai client contre le vrai backend, délais 0, 45 et 60 | voir ci-dessous |

**Vrai serveur** (conteneurs `qafe014-*` dédiés, retirés ensuite ; copie `git archive` du backend) :

| Scénario | Délai | Résultat |
|---|---|---|
| Réponse perdue puis renvoi | 60 | 200 puis 200, session continue |
| Deux clients, même stockage, verrou | 60 | deux envois successifs de jetons différents, aucune réutilisation |
| Réponse perdue | 0 | 401, `refresh_token_reuse_detected`, session fermée aussitôt |
| Requête jamais partie | 0 | 200, session conservée |
| Renvoi parti à 34 s, 15 s de latence | 60 | accepté |
| Renvoi parti à 34 s, 15 s de latence | **45** | **401, appareil révoqué** |

Les deux « clients » sont deux instances dans un processus, avec un verrou simulé.

**Mutations** (copie temporaire, `src/api` et `SessionCut`) : 28 essayées, 23 détectées, 5 survivantes (MAJEUR 3, MINEUR 3).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Sort inconnu : renvoi, la session continue | `resume.test.ts` (8 cas), `SessionCut`, e2e | oui ; voir MAJEUR 2 |
| Limite depuis le premier envoi, avec marge, après rechargement | 34 999 / 35 000 ms, « après un rechargement », e2e | oui |
| Au-delà : sans renvoi | `client.test.ts`, e2e | oui à 60 s ; pas si le serveur est réglé sous 55 s (MAJEUR 1) |
| Un seul à la fois entre onglets ; session ni ressuscitée ni fermée | `resume.test.ts`, e2e | oui avec Web Locks |
| Horloge, veille : pas de renvoi dans le doute | « doute sur l'horloge », attente étirée | oui ; limite au rechargement (risque 2) |
| Renvois bornés, rien de personnel stocké | « cinq envois au plus », URL et console | oui ; voir MAJEUR 3 |

**Deux onglets, déconnexion, reconnexion.** Déconnexion puis nouvelle connexion pendant une attente : un seul envoi, nouveau jeton intact, session non fermée. Attente du verrou bornée à 20 s.

**Réponses.** 401 : session fermée. 400 et 429 au premier envoi : jeton intact. 5xx, corps tronqué, délai : renvois bornés. Hors ligne avéré : rien ne part. Aucune boucle : 3 envois par demande, 5 par jeton. Ancien marqueur `1` : aucun renvoi.

**Données sensibles.** Le marqueur est lié au jeton par ses 12 derniers caractères (partie de la signature HS256), rangés à côté du jeton complet. Si l'écriture du nouveau jeton échoue, cette fin d'un jeton consommé reste seule, sans valeur exploitable. Rien dans la console ni dans l'URL ; le nom du verrou ne porte que le repère aléatoire de session.

## 4. Problèmes

### [MAJEUR] 1. Le seuil du risque « délai serveur » est faux : 55 s, pas 35 s
- **Où :** `docs/handoffs/FE-014-front.md` §1 (« inférieur à 35 s ») et §7 risque 1 ; `CLAUDE.md:80` ; `frontend/src/api/resend.ts:12`.
- **Observé :** le dernier départ est à 35 s, mais l'arrivée peut atteindre 55 s. Avec le serveur réel réglé à 45 s, un renvoi parti à 34 s avec 15 s de latence révoque l'appareil.
- **Attendu :** tout réglage sous 55 s (60 s avec la marge annoncée) expose à la révocation. `CLAUDE.md` affirme que le renvoi a lieu « que dans le délai de grâce du serveur » : le client ne le connaît pas, il suppose 60 s.
- **À faire avant fusion (documentation seule) :** corriger ces trois textes, et signaler près du réglage backend (`.env.example`, handoff BE-013-b) que l'abaisser exige de revoir `resend.ts`.
- **Reproduire :** client réel, `sleep` de 34 s, 15 s avant `fetch`, serveur avec `REFRESH_REUSE_GRACE_SECONDS=45`.

### [MAJEUR] 2. « Réessayez tout de suite » épuise le budget et ferme la session
- **Où :** `frontend/src/api/client.ts:254-275`, `resend.ts:20` (`MAX_SENDS`), `errors.ts:116`.
- **Observé :** réseau coupé. La première demande consomme 3 envois en 4 s. La personne obéit au message 1 s plus tard : 2 envois de plus, puis « Se reconnecter », à environ 6 s du premier envoi. Le réseau revenu à 10 s ne sert plus à rien, alors que la fenêtre court jusqu'à 35 s. Deux onglets épuisent les 5 envois sans aucun geste.
- **Attendu :** un appui pendant une coupure brève ne doit pas condamner la session. Pistes : ne pas compter les échecs immédiats, espacer les essais, ou un message qui invite à attendre le retour du réseau.
- **Portée :** pas de régression (`main` perd la session dès le premier échec), mais le bénéfice de la tâche disparaît dans ce cas courant.
- **Reproduire :** serveur simulé toujours en échec réseau, `sleep` qui avance l'horloge ; appeler la requête deux fois à 1 s d'écart.

### [MAJEUR] 3. Borne « premier envoi » après rechargement non testée
- **Où :** `frontend/src/api/client.ts:234` et `:256`.
- **Observé :** remplacer le compte total (`recordSend()`) par le compte de la demande courante (`retry + 1`) laisse tous les tests verts. Avec cette faute, un 429 ou un 400 au premier essai d'une nouvelle demande effacerait le marqueur d'un jeton déjà parti ; il repartirait ensuite avec une fenêtre neuve, donc révocation.
- **Attendu :** un test « envoi perdu, rechargement, 429 : le marqueur et l'instant d'origine restent ». Le comportement actuel est correct.

### [MINEUR] 1. 429 au troisième envoi : consigne qui mène à la reconnexion
- **Où :** `client.ts:298-306`.
- **Observé :** `resumable=true` et « Trop de tentatives. Réessayez dans 10 minutes. » ; attendre 10 minutes ferme la session. Au deuxième envoi, le même 429 donne correctement « il faut vous reconnecter ».
- **Attendu :** examiner `Retry-After` avant l'épuisement des attentes automatiques.

### [MINEUR] 2. Onglet figé détenteur du verrou
- **Où :** `frontend/src/api/sessionLock.ts`.
- **Observé :** l'attente est bornée, pas la détention. Tant que l'onglet qui tient le verrou reste suspendu, les autres reçoivent « Le réseau met trop de temps à répondre » après 20 s, à chaque essai. La session est conservée. Cas absent du §7.

### [MINEUR] 3. Autres mutations survivantes
`client.ts` : `tokens.sync()` avant d'appliquer la réponse ; `tokens.ts` : garde `!saved` de `setSent`. Les deux autres (`Math.max` des horloges) restent bornées par la tolérance de 2 s.

### [MINEUR] 4. Messages
- Un 500 ou 503 du serveur affiche « La connexion a coupé ».
- Sur délai dépassé, la personne attend environ 41 s (deux envois de 20 s) puis voit « Se reconnecter », jamais « Réessayez ».
- Passé 35 s, le bouton reste « Réessayer » et mène à la connexion (déclaré au §6).

### [MINEUR] 5. Risque 3 décrit trop étroitement
Un appareil mis en veille pendant qu'une requête attend sa connexion peut l'émettre après la fenêtre ; ce n'est pas seulement le fait d'un intermédiaire. Déduit, non reproduit.

## Avis sur les cinq risques du handoff

| Risque | Exact ? | Comparé à `main` | Accord du responsable |
|---|---|---|---|
| 1. Délai serveur abaissé | non : seuil 55 s (MAJEUR 1) | `main` : reconnexion sans révocation. Branche : reconnexion, révocation, fausse alerte, parfois immédiate | **oui** |
| 2. Horloge reculée entre deux chargements | oui | même reconnexion, plus une révocation et une fausse alerte | à noter, pas d'accord séparé |
| 3. Requête retardée au-delà de 20 s | incomplet (MINEUR 5) | idem 2 | à noter |
| 4. Quota | oui ; en panne 5xx, trois fois plus d'appels par demande | `main` : un envoi | non |
| 5. Jeton volé | oui | les rejeux légitimes augmentent | déjà accepté le 2026-12-24 (BE-013-b §7) ; une mention suffit |

Manquent au §7 : les MAJEUR 2, le MINEUR 2. Les cas sans Web Locks sont exacts, et `main` y fait pire (double envoi systématique, constaté par la QA BE-013-b).

**Aucun risque ne justifie de refuser la fusion** tant que le serveur reste à 60 s. Conditions : accord sur le risque 1 ; serveur BE-013-b entièrement déployé avant ce front ; ne pas revenir à un réglage sous 55 s ou à un backend antérieur sans retirer ce comportement.

## 5. Tâches de suivi proposées
- Corriger les textes du MAJEUR 1 (avant fusion).
- Budget d'envois et message pendant une coupure (MAJEUR 2).
- Test du marqueur après rechargement et 429/400 (MAJEUR 3).
- Backend : communiquer le délai de grâce au client (handoff §8), ce qui supprime le risque 1.
- 429 au troisième envoi ; messages du MINEUR 4.

## Non vérifié
Node 22 et la CI ; vrais onglets contre le vrai serveur (les parcours à deux onglets simulent l'API) ; Firefox, Safari, bfcache, appareils réels, veille et onglet figé réels ; propagation de `localStorage` entre processus ; saisie en cours dans un navigateur réel (tests unitaires seulement) ; reprise par `refetchOnReconnect` ; Lighthouse ; `stryker` (mutations manuelles) ; agents de relecture spécialisés non lancés.

---

## Contre-revue – corrections

**Date :** 2026-12-24
**Commit examiné :** c3099bf79e42da4f4aa03edab46a66200e6200a3 (`git diff 291d452..HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 5

L'accord du responsable du projet sur le risque 1 lui est déjà demandé ; il reste requis avant la fusion et n'entre pas dans ce verdict.

### Sort des constats
| Constat | État | Vérification |
|---|---|---|
| Majeur 1, seuil 55 s | corrigé | handoff §1 et §7, `resend.ts`, `CLAUDE.md` (une seule phrase), `.env.example` (3 lignes de commentaire) |
| Majeur 2, budget épuisé | corrigé | calendrier 0, 1, 4, 12, 20, 28, 34 s ; coupure de 10 s avec appuis reprise sur le vrai serveur |
| Majeur 3, marqueur après rechargement | corrigé | la mutation « compte de la demande courante » est tuée |
| Mineur 1, 429 au troisième envoi | corrigé | test et essai |
| Mineur 3, `sync` et `!saved` | corrigé | les deux mutations sont tuées |
| Mineur 4, message 5xx | corrigé | test, mutation tuée |
| Mineurs 2, 4 (délai dépassé), 5 | documentés | §7, risques 3, 6 et 7 ; descriptions exactes |

### Calendrier : essais
- Dix demandes simultanées répétées sur un même stockage : 7 envois, le dernier à 34 s.
- 150 séquences aléatoires (latences, 429, minuteries en retard, rechargements) : 7 envois au plus, aucun départ à 35 s ou après.
- Heure reculée pendant l'attente, marqueur à trois champs de 291d452 : aucun envoi.
- Aucune boucle observée avec des horloges qui avancent ; session non fermée avant l'envoi de 34 s par épuisement. Avec des échecs lents (20 s), elle se ferme vers 40 s, comme documenté.

### Vrai code serveur, vraies horloges
Conteneurs `qafe014-*` dédiés, retirés ensuite.

| Scénario | Délai | Envois (s) | Résultat |
|---|---|---|---|
| Réponse perdue | 60 | 0, 1 | accepté |
| Réponse perdue | 45 | 0, 1 | accepté |
| Réponse perdue | 0 | 0, 1 | 401, appareil révoqué |
| Requête jamais partie | 0 | 0, 1 | session conservée |
| Coupure de 10 s | 60 | 0, 1, 4, 13 | session reprise |
| Deux onglets puis rechargement | 60 | 0, 1, 4, 12, 20 | session reprise |
| Départ à 34 s, 15 s de latence | 60 | arrivée 50,2 | accepté |
| Départ à 34 s, 15 s de latence | 45 | arrivée 50,2 | 401, appareil révoqué |

Un premier essai concurrent partageait par erreur un seul verrou entre des sessions distinctes ; les deux dernières lignes viennent de la reprise avec un verrou par session.

### Mutations
21 sur les fichiers corrigés : 18 détectées, 3 survivantes (MINEUR 3).

### Échec intermittent de `HomePage.test.tsx`
Cause trouvée et reproduite à volonté, à l'identique, sur `origin/main` et sur c3099bf : **la branche n'y est pour rien**, et ce n'est pas une fuite entre tests.
`useNearMe.ts:30-35` marque la page quittée dans le nettoyage d'un `useEffect`. Au premier chargement de la page paresseuse, le nouvel écran est déjà dans le DOM avant ce nettoyage. Une position reçue dans cet intervalle remplace `/cartes` par `/?commune=kaloum&quartier=kaloum-boulbinet`.
**Reproduire :** dans le test, appeler la réponse de géolocalisation depuis un `MutationObserver` dès que le titre « Mes cartes de fidélité » apparaît (lancer ce seul test) ; échec au premier passage.
C'est un défaut du produit, antérieur, à fenêtre très étroite. Suite proposée : `useLayoutEffect`, avec ce test.

### Contrôles sur c3099bf (Node 21.0.0)
| Vérification | Résultat |
|---|---|
| `test:cov` | 59 fichiers, 1168 verts ; lignes 99,08 %, branches 94,40 % |
| `lint`, `typecheck`, `api:check` | OK |
| `build` | `index` 111,78 Ko + `schemas` 40,33 Ko gzip |
| Playwright | `--workers=1` : 168 passed. Un premier passage à 2 processus, machine saturée (charge de 117, 1,3 h), a donné 14 échecs sur des fichiers variés, tous verts à la reprise |

TDD : `0697a74` et `16d08c6` précèdent `7379f83`. Rejoués : 10 échecs sur 60, puis 13 sur 62. Le « 1 failed, 61 passed » du handoff a été obtenu contre du code non commité.

### Problèmes restants
#### [MINEUR] 1. La borne peut atteindre 8 envois, pas 7
- **Où :** `client.ts:270-277`, `resend.ts:45-48`.
- **Observé :** une minuterie qui sonne 1 ms tôt fait partir le dernier envoi à 33,999 s, puis un autre 5 ms après (0, 999, 3998, 11997, 19996, 27995, 33999, 34004). Aucun départ hors fenêtre.
- **Attendu :** revérifier que le créneau est atteint après l'attente, ou annoncer 8.
- **Reproduire :** `sleep` qui avance les horloges de `ms - 1`, requête de 5 ms.

#### [MINEUR] 2. Un appui peut patienter bien plus de 8 s
- **Où :** `client.ts:268-270` ; handoff §6.
- **Observé :** après un 429 avec `Retry-After: 30`, la demande suivante attend 30 s sous verrou, sans retour visible propre ; les autres onglets abandonnent à 20 s. Le §1 dit « hors `Retry-After` » et le §7 cite le verrou, mais le §6 annonce « jusqu'à 8 s ». Cas rare.

#### [MINEUR] 3. Deux comportements non testés
`client.ts:204` : sans `sent.notBefore < windowMs`, l'échec de l'envoi de 34 s proposerait encore « Réessayez » ; tous les tests restent verts. `client.ts:273` : la sortie sans envoi après l'attente peut être retirée sans échec (la garde suivante empêche tout envoi). La troisième survivante est équivalente.

#### [MINEUR] 4. Course antérieure sur l'accueil
Voir plus haut. Hors branche.

#### [MINEUR] 5. Chiffres du handoff
Couverture annoncée 99,11 % et 94,49 %, mesurée 99,08 % et 94,40 %.

### Non vérifié
Node 22 et CI ; vrais navigateurs contre le vrai serveur ; Firefox, Safari, bfcache, veille et onglet figé réels ; les 120 répétitions de `session-reload` ; Lighthouse ; `stryker`.
