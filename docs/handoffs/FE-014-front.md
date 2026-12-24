# Handoff FE-014 – Reprendre un renouvellement de session interrompu

**Agent :** frontend-react
**Branche :** feat/FE-014-reprise-renouvellement (depuis `origin/main` 9643ff8)
**Statut :** PRÊT POUR QA (corrections du rapport `docs/qa/FE-014-front.md` ; risques du §7 acceptés par le responsable du projet le 2026-12-24, délai serveur maintenu à 60 s)

## 1. Règle retenue

Le serveur accepte le dernier refresh remplacé si `|maintenant - rotation| < délai` (0 à 60 s, 60 par défaut), sinon il révoque l'appareil. Le client ignore le délai réglé et l'instant de la rotation.

**Calcul de la fenêtre.** La rotation n'a pas pu avoir lieu avant le premier envoi : mesurer depuis celui-ci ne fait que raccourcir la fenêtre. Un renvoi arrive au serveur au plus tard un délai maximal de requête (20 s, `DEFAULT_TIMEOUT_MS`) après son départ.

```
dernier départ < 60 s - 20 s (requête) - 5 s (marge) = 35 s après le premier envoi
```

Au pire, le renvoi arrive à 55 s. La marge de 5 s couvre l'écart d'horloge entre serveurs (BE-013-b §7 : la fenêtre réelle peut raccourcir d'autant), les minuteries et le traitement. La fenêtre est calculée à partir de `timeoutMs` : elle raccourcit s'il augmente. BE-013-b §6 proposait 45 s ; avec 20 s de délai maximal, un départ à 45 s pouvait arriver à 65 s.

Cette fenêtre suppose un délai serveur de **60 s**. Un renvoi pouvant arriver jusqu'à 55 s, **un serveur réglé sous 55 s (60 s avec la marge), ou antérieur à BE-013-b, peut révoquer l'appareil.** La QA l'a reproduit à 45 s.

**Calendrier des envois** (QA, majeur 2). Les envois sont bornés par le temps, et non plus par un budget qu'un réseau coupé épuisait en 6 s.

- Écart minimal entre deux envois d'un même jeton : 1 s après le premier, 3 s après le deuxième, 8 s ensuite ; un dernier créneau à 34 s.
- Une demande arrivée trop tôt **attend son créneau** (8 s au plus, hors `Retry-After`) au lieu de consommer un essai. Elle revérifie ensuite session, réseau et horloges.
- Une demande fait d'elle-même au plus deux renvois, chacun après 3 s d'attente au plus (0, 1, 4 s sur un échec rapide).
- **Borne : sept envois par jeton** (0, 1, 4, 12, 20, 28, 34 s), quels que soient les gestes, les onglets et les rechargements. La session n'est fermée par épuisement qu'après l'envoi de 34 s.
- Quota serveur : 60 requêtes / 15 min par IP. Une reprise coûte au pire 7 requêtes reçues, contre 1 sur `main` et 5 dans la version précédente. Lors d'une coupure réseau elles n'atteignent pas le serveur ; lors d'une panne 5xx, si.

| Cas | Effet |
|---|---|
| Coupure, délai dépassé, corps tronqué ou inexploitable, 5xx, autre statut inattendu | Renvoi aux créneaux ; puis « La connexion a coupé » (ou « Le service rencontre un problème » pour un 5xx) « Réessayez tout de suite, sinon il faudra vous reconnecter. » |
| Plus de renvoi possible (35 s, envoi de 34 s fait, doute, pas de Web Locks) | Comme avant : « Se reconnecter », puis session fermée à la demande suivante, sans envoi |
| 401 | Session fermée |
| 429 au premier envoi ; 400 au premier envoi | Jeton intact, marqueur retiré (inchangé) |
| 429 à un renvoi | `Retry-After` qui tient dans la fenêtre : noté dans le marqueur, respecté par toutes les demandes. Sinon plus de renvoi, et reconnexion annoncée aussitôt. Le marqueur reste |
| 400 à un renvoi | Plus de renvoi automatique, marqueur conservé |
| Hors ligne avéré | Rien ne part ; le jeton repart au retour si la fenêtre est encore ouverte |
| Session changée entre-temps (ici ou ailleurs) | Ni renvoi, ni résurrection, ni fermeture |

**Horloges** (`resend.ts`). L'instant du premier envoi est en heure murale, seule à survivre à un rechargement. Tant que la page vit, on compare avec `performance.now()` : un écart de plus de 2 s (heure réglée, veille) interdit le renvoi. Un instant postérieur à l'heure courante aussi. Tout refus dû au temps est définitif (marqueur `1`). Contrairement à `verifyBlocks.ts`, qui retient l'horloge la plus avancée, ici un désaccord suffit à refuser.

**Onglets.** Verrou `navigator.locks` nommé `boutik224.refresh:<repère de session>` (repère aléatoire déjà stocké) : un envoi à la fois, et une nouvelle session n'attend pas le verrou de l'ancienne. Sous le verrou, le stockage est relu. Attente du verrou bornée à 20 s.

**Stockage.** `boutik224.refresh_sent` contient `<premier envoi en ms>:<nombre>:<prochain créneau en ms après le premier>:<12 derniers caractères du refresh>`. Le refresh complet est déjà dans la clé voisine : aucune donnée personnelle ni nouveau secret. La fin du jeton évite qu'un onglet lisant entre deux écritures attribue les envois de l'ancien au nouveau. L'ancienne valeur `1` interdit le renvoi.

### Délai serveur réglé à 0 (ou inférieur à 55 s)

| La première requête… | Avant | Maintenant |
|---|---|---|
| n'a pas atteint le serveur | reconnexion | **session conservée** |
| a été traitée | reconnexion ; l'appareil reste actif côté serveur, avec un jeton que plus personne n'a | reconnexion ; **appareil révoqué**, une « réutilisation » comptée et journalisée à tort |

La personne n'est jamais moins bien servie sur l'obligation de se reconnecter. Deux différences réelles : (1) la fermeture peut être immédiate, au lieu d'attendre son prochain geste, et une saisie en cours est alors perdue sans message préalable ; (2) `boutik_refresh_reuse_detected_total` monte pour de faux vols, ce qui brouille une alerte. C'est aussi ce qui se passe pendant un déploiement progressif (réglage à 0) ou un retour à un backend antérieur à BE-013-b. Aucune information du serveur n'est indispensable : pas de blocage.

## 2. Critères → tests

`R` = `src/api/resume.test.ts`, `C` = `client.test.ts`, `E` = `e2e/session-reload.spec.ts`.

| Critère de la fiche | Tests |
|---|---|
| Sort inconnu : renvoi, la session continue | R « sort inconnu : le même jeton repart » (8 cas) ; `SessionCut` « réseau revenu » ; E « la session reprend toute seule » |
| Limite depuis le premier envoi, avec marge, après rechargement | R « limite comptée depuis le premier envoi » (34 999 / 35 000 ms, non prolongée, `timeoutMs`), « après un rechargement » ; E « un rechargement dans le délai » |
| Au-delà : sans renvoi | C « après %s et le délai passé » ; R « retour après le délai » ; E « au-delà du délai » |
| Un seul à la fois, entre onglets | R « plusieurs onglets », « deux onglets déjà ouverts » ; E « deux onglets ouverts ensemble » |
| Session changée ni ressuscitée ni fermée | R « session changée entre deux envois » (5 cas) ; C « gardes de session » |
| Horloge, veille, arrière-plan | R « doute sur l'horloge », « attente étirée », « heure reculée / avancée » au rechargement |
| Envois bornés, rien de personnel stocké | R « cinq envois au plus », « ni par l'URL ni par la console » |
| Hors ligne puis retour | R « hors ligne puis retour du réseau » |
| 400, 401, 429, 5xx, corps tronqué, délai | R « réponses à un renvoi », C |

### Réserves de la QA FE-014

| Réserve | Correctif | Test |
|---|---|---|
| Majeur 1, seuil 35 s faux | §1, §7, `resend.ts`, `CLAUDE.md`, `backend/.env.example` | documentation |
| Majeur 2, budget épuisé | Calendrier du §1 | R « calendrier des envois » ; E « Réessayer pendant la coupure » |
| Majeur 3, marqueur après rechargement | Comportement déjà correct, test ajouté | R « jeton déjà parti, puis rechargement » (429, 400) |
| Mineur 1, 429 au troisième envoi | `Retry-After` examiné à chaque envoi | R « 429 au troisième envoi » |
| Mineur 3, `sync` et `!saved` | Tests ajoutés | R « écritures concurrentes et jeton non conservé » |
| Mineur 4, message 5xx | Message distinct | R « le message ne parle pas de coupure » |
| Mineurs 2, 4 (délai dépassé), 5 | Non corrigés, documentés au §7 | |

### Défaut signalé par la QA BE-013-b (intégration) : deux onglets envoyaient le même jeton

Reproduit sur le client et les jetons de `main` (R « déjà ouverts » : 3 échecs sur 3, `R0` envoyé deux fois). Avec Web Locks, un seul envoi ; sans, l'onglet qui trouve un envoi d'un autre vieux de moins de 20 s n'envoie rien et ne ferme rien, puis reprend le jeton reçu. Cas restants au §7.

Les deux mineurs demandés sont traités : `ShopCreatePage.test.tsx` recompte les renouvellements ; `render.tsx` abandonne les attentes avec leur test (`render.test.tsx`).

### Tests existants modifiés (la règle change)

Web Locks est désormais simulé dans `src/test/setup.ts` (`locks.ts`), comme dans les navigateurs visés.

| Test | Avant → après | Protection au-delà du délai |
|---|---|---|
| C « 503 : une seule requête » | 1 → 3 envois, session conservée | bornée par R « sept envois au plus » |
| C « délai dépassé ou coupure » | 1 → 3 envois | idem |
| C « au rechargement : un seul envoi » (4 cas) | 3 envois de `R0`, toujours aucune requête anonyme | ligne suivante |
| C « la demande suivante ferme sans renvoyer » (4 cas) | 60 s passent d'abord ; puis aucun envoi | assertion conservée |
| C « un 200 illisible consomme aussi le jeton » | idem : après 60 s, aucun envoi | conservée |
| C « page rechargée pendant un refresh » | la seconde page attend le verrou et envoie `R1`, jamais `R0` | le rechargement réel est dans E |
| C « demande de se reconnecter » (8 cas) | la réponse arrive après 60 s ; assertions inchangées | conservée |
| C « 401 arrivé après l'échec » | erreur réessayable ; 3 envois, rien de plus pour le 401 tardif | |
| `tokens.test.ts` (2 tests) | `isRefreshSent`/`setRefreshSent` → `getSent`/`setSent` | assertions conservées |
| `SessionCut` (5 écrans) | « Se reconnecter » testé après 60 s ; ajout du cas « dans le délai » | conservée |
| `ImageUploader` « refresh coupé » | après 60 s | conservée |
| `ShopCreatePage` « relecture qui exige de se reconnecter » | réponse après 60 s ; nombre revérifié | conservée |
| E « envoyé qu'une fois » (2 parcours) | remplacés par 6 parcours ; « sans Web Locks » garde « un seul envoi » | E « au-delà du délai » |

Tests de cette branche changés par le calendrier : « cinq envois au plus » remplacé par « sept envois au plus » ; « 429 : attend Retry-After » (7 s dépasse l'attente automatique : la demande suivante attend) ; le marqueur porte le créneau (`tokens.test.ts` compris) ; `resume.test.ts` simule les horloges partout.

## 3. Preuve de l'échec initial (ROUGE)

Premier lot, commit `edbd5e0` :
```
Test Files  4 failed | 54 passed (58)
     Tests  41 failed | 1105 passed (1146)
  × resume.test.ts > coupure réseau : la session continue
  × resume.test.ts > un seul envoi à la fois, le second onglet prend le nouveau jeton
  × SessionCut > réseau revenu : « Réessayer » reprend la session sans nouveau code
```
(Un second passage en mode détaillé a donné 43 échecs : deux échecs en cascade d'un test laissant une requête en vol, verts isolément.)

Second lot (QA BE-013-b), commit `a473daa`. Résultat obtenu contre le premier correctif, alors non commité (sur le commit seul : 46 échecs, dont ces 4 ; relevé par la QA) :
```
Tests  4 failed | 47 passed
  × sans Web Locks : un seul envoi, et la session de personne n'est fermée
  × sans Web Locks, envoi d'un autre onglet resté sans réponse
  × stockage qui refuse toute écriture : pas pris pour une déconnexion
  × cette tentative ne part pas dans le test suivant
```
Le troisième était une régression introduite par mon premier jet, jamais commitée dans un `feat` : relire le stockage activement prenait un stockage en lecture seule pour une déconnexion.

Parcours Playwright, **écrits après le code** : rejoués sur une copie d'`origin/main`, 4 échecs sur 5 (le cinquième, sans Web Locks, décrit le comportement inchangé).

Troisième lot (QA FE-014) :
```
Tests  10 failed | 50 passed (60)     resume.test.ts : calendrier, 429 au 3e envoi, message 5xx, marqueur
Tests   1 failed | 61 passed (62)     onglet ralenti pendant l'attente d'un créneau
```
Les tests du majeur 3 (cas 400) et du mineur 3 passaient d'emblée ; les mutations correspondantes les font échouer.

## 4. Résultats (VERT), Node 21.0.0

```
npm run test:cov   59 fichiers, 1168 tests verts ; lignes 99,11 %, branches 94,49 %
                   client.ts 99,3 %, resend.ts et sessionLock.ts 100 %, tokens.ts 95,3 % (lignes)
npm run lint       OK
npm run typecheck  OK
npm run api:check  OK (schéma inchangé)
npm run build      OK ; index 111,78 Ko + schemas 40,33 Ko gzip (< 200 Ko)
CI=1 npx playwright test                       168 passed
session-reload.spec.ts --repeat-each 20        120 passed
```

**Un échec intermittent observé, une fois** (`test:cov` sur `24b9ca2`, machine très chargée) : `HomePage.test.tsx`, « page quittée avant la réponse » (l'adresse gardait `?commune=…`). Ensuite : fichier seul 25/25 sur la branche et 25/25 sur `main`, suite complète 8/8, `test:cov` 1168/1168. Non reproduit. Ce test n'utilise ni session ni renouvellement ; cause probable, non démontrée : la position arrive avant le démontage effectif de l'accueil.

Mutations sur les corrections (12 : compte total, `sync`, `!saved`, écarts, dernier créneau, `Retry-After`, limites automatiques, 400, revérification, message 5xx) : toutes détectées, après ajout d'un test pour la limite de renvois par demande. Les 16 mutations du premier passage portaient sur le code d'avant le calendrier et n'ont pas été rejouées.

## 5. Contrat d'API

Aucun changement, aucun nouvel appel.

## 6. Écrans et parcours

Aucun nouvel écran. Nouveaux messages d'erreur (`errors.ts`, avec le bouton « Réessayer » existant). Un appui peut patienter jusqu'à 8 s (créneau) avant d'envoyer. Pendant une reprise (un envoi précédent resté au sort inconnu), après une réponse portant `Retry-After` (429, mais aussi 503 ou autre statut), il patiente jusqu'à l'instant imposé, s'il tient dans la fenêtre : un peu moins de 35 s au pire, sous verrou (les autres onglets abandonnent à 20 s avec « Le réseau met trop de temps à répondre », session conservée). Attente gardée volontairement, voir FE-015. Si la personne touche « Réessayer » après les 35 s, elle arrive à la connexion avec « Votre session a expiré » : le message l'annonce, mais le libellé du bouton ne change pas tout seul à l'échéance.

## 7. Risques nouveaux à faire accepter et cas restants

Risques :
1. **Délai serveur abaissé** (moins de 55 s, 60 s avec la marge, 0 compris, ou backend antérieur) : voir §1. Fausses réutilisations, et appareil révoqué. Conditions de fusion : accord du responsable ; BE-013-b entièrement déployé avant ce front ; ni réglage abaissé ni retour arrière sans retirer ce comportement. Signalé dans `backend/.env.example`.
2. **Horloge reculée entre deux chargements de page**, de moins que le temps écoulé : le client croit être dans la fenêtre et renvoie trop tard. Résultat : reconnexion (comme avant) et une fausse réutilisation. Aucune horloge monotone ne survit au rechargement.
3. **Requête émise ou livrée après la fenêtre** : retenue par un intermédiaire après l'abandon, ou appareil mis en veille pendant qu'elle attend sa connexion (déduit, non reproduit). Même résultat.
4. **Quota** : jusqu'à sept envois par jeton, sur 60 / 15 min par IP (NAT des opérateurs).
5. Le risque du jeton volé (BE-013-b §7) ne change pas, mais les rejeux légitimes deviennent plus fréquents : le compteur `replay_accepted` isole encore moins un vol.
6. **Onglet figé détenteur du verrou** : l'attente du verrou est bornée (20 s), pas sa détention. Tant que cet onglet reste suspendu, les autres affichent « Le réseau met trop de temps à répondre » à chaque essai ; la session est conservée. Non corrigé : voler le verrou rouvrirait le double envoi. Même effet, borné, quand un onglet attend un long `Retry-After` sous verrou.
7. **Délai dépassé** : après deux envois de 20 s la fenêtre est close ; la personne attend environ 41 s puis lit « Se reconnecter », sans avoir vu « Réessayez ».

Un seul envoi à la fois n'est **pas** garanti dans ces cas :
- **Sans Web Locks** (Safari avant 15.4, page en HTTP hors `localhost`, verrou refusé) : deux onglets qui lisent le stockage au même instant, avant que l'un ait écrit le marqueur, envoient tous deux. `localStorage` n'offre pas d'écriture atomique. Avec 60 s : deux 200. Avec 0 : appareil révoqué. Aucun renvoi dans ces navigateurs ; un rechargement pendant un envoi affiche une erreur réessayable 20 s, au lieu de fermer aussitôt.
- **Propagation du stockage entre processus** : un onglet qui obtient le verrou pourrait lire encore l'ancien jeton. Il le renverrait dans la fenêtre (accepté avec 60 s, révoquant avec 0). Non observé (20 répétitions à deux onglets sous Chromium), non exclu.
- **Onglet resté sur l'ancienne version** du front pendant la mise à jour : il ne prend pas le verrou.

## 8. Demandes au backend (facultatif, non bloquant)

Communiquer au client le délai de grâce en vigueur (par exemple un entier `refresh_reuse_grace_seconds` dans la réponse de `/auth/verify/` et `/auth/refresh/`). La fenêtre deviendrait `délai - 25 s`, et aucun renvoi ne partirait quand il vaut 0 : le risque 1 disparaîtrait. Rien n'a été inventé côté client.

## 9. Non vérifié

Node 22 (absent de la machine) et CI ; backend réel de bout en bout par l'auteur (la QA l'a joué sur 291d452 à 0, 45 et 60 s, donc avant le calendrier) ; Firefox, Safari, bfcache et appareils réels (veille, onglet gelé) ; horloges réellement réglées (simulées) ; reprise automatique par `refetchOnReconnect` de TanStack Query. Pas d'agent de revue lancé (aucun outil disponible) : relecture et mutations par l'auteur seulement.

## 10. Commits

- `edbd5e0`, `a473daa` test(api) : rouges des deux premiers lots
- `1d2d4b8` feat(api) : reprise d'un renouvellement interrompu (contient le correctif de `render.tsx`)
- `47427c6` test(front) : parcours, session changée pendant l'attente du verrou
- `291d452` docs(front) : handoff, `CLAUDE.md`, statut
- `fb24100` docs(qa) : rapport FE-014 (tel quel)
- puis, pour la QA : test(api) rouge du calendrier ; test(api) rouge de l'attente interrompue ; feat(api) créneaux ; test(api) limite par demande ; test(front) « Réessayer » ; docs du seuil ; ce handoff

Pas de commit `refactor` séparé.
