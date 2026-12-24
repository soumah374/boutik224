# Handoff FE-014 – Reprendre un renouvellement de session interrompu

**Agent :** frontend-react
**Branche :** feat/FE-014-reprise-renouvellement (depuis `origin/main` 9643ff8)
**Statut :** PRÊT POUR QA (revue de sécurité requise ; risques du §7 à faire accepter)

## 1. Règle retenue

Le serveur accepte le dernier refresh remplacé si `|maintenant - rotation| < délai` (0 à 60 s, 60 par défaut), sinon il révoque l'appareil. Le client ignore le délai réglé et l'instant de la rotation.

**Calcul de la fenêtre.** La rotation n'a pas pu avoir lieu avant le premier envoi : mesurer depuis celui-ci ne fait que raccourcir la fenêtre. Un renvoi arrive au serveur au plus tard un délai maximal de requête (20 s, `DEFAULT_TIMEOUT_MS`) après son départ.

```
dernier départ < 60 s - 20 s (requête) - 5 s (marge) = 35 s après le premier envoi
```

Au pire, le renvoi arrive à 55 s. La marge de 5 s couvre l'écart d'horloge entre serveurs (BE-013-b §7 : la fenêtre réelle peut raccourcir d'autant), les minuteries et le traitement. La fenêtre est calculée à partir de `timeoutMs` : elle raccourcit s'il augmente. BE-013-b §6 proposait 45 s ; avec 20 s de délai maximal, un départ à 45 s pouvait arriver à 65 s.

**Envois.** Jusqu'à trois par demande (attentes de 1 s puis 3 s, ou `Retry-After` s'il est plus long), cinq au plus pour un même jeton, tous onglets et rechargements confondus.

| Cas | Effet |
|---|---|
| Coupure, délai dépassé, corps tronqué ou inexploitable, 5xx, autre statut inattendu | Renvoi dans les limites ; puis « La connexion a coupé. Réessayez tout de suite, sinon il faudra vous reconnecter. » |
| Plus de renvoi possible (35 s, cinq envois, doute, pas de Web Locks) | Comme avant : « Se reconnecter », puis session fermée à la demande suivante, sans envoi |
| 401 | Session fermée |
| 429 au premier envoi ; 400 au premier envoi | Jeton intact, marqueur retiré (inchangé) |
| 429 à un renvoi | Attend `Retry-After` s'il tient dans la fenêtre ; sinon plus de renvoi. Le marqueur reste : le premier envoi a pu aboutir |
| 400 à un renvoi | Plus de renvoi automatique, marqueur conservé |
| Hors ligne avéré | Rien ne part ; le jeton repart au retour si la fenêtre est encore ouverte |
| Session changée entre-temps (ici ou ailleurs) | Ni renvoi, ni résurrection, ni fermeture |

**Horloges** (`resend.ts`). L'instant du premier envoi est en heure murale, seule à survivre à un rechargement. Tant que la page vit, on compare avec `performance.now()` : un écart de plus de 2 s (heure réglée, veille) interdit le renvoi. Un instant postérieur à l'heure courante aussi. Tout refus dû au temps est définitif (marqueur `1`). Contrairement à `verifyBlocks.ts`, qui retient l'horloge la plus avancée, ici un désaccord suffit à refuser.

**Onglets.** Verrou `navigator.locks` nommé `boutik224.refresh:<repère de session>` (repère aléatoire déjà stocké) : un envoi à la fois, et une nouvelle session n'attend pas le verrou de l'ancienne. Sous le verrou, le stockage est relu. Attente du verrou bornée à 20 s.

**Stockage.** `boutik224.refresh_sent` contient `<premier envoi en ms>:<nombre>:<12 derniers caractères du refresh>`. Le refresh complet est déjà dans la clé voisine : aucune donnée personnelle ni nouveau secret. La fin du jeton évite qu'un onglet lisant entre deux écritures attribue les envois de l'ancien au nouveau. L'ancienne valeur `1` interdit le renvoi.

### Délai serveur réglé à 0 (ou inférieur à 35 s)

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

### Défaut actuel signalé par la QA BE-013-b (intégration) : deux onglets envoyaient le même jeton

Reproduit sur le client et les jetons de `HEAD` avant correctif (R « déjà ouverts » : 3 échecs sur 3, `R0` envoyé deux fois). Corrigé : avec Web Locks, un seul envoi ; sans Web Locks, l'onglet qui trouve un envoi d'un autre onglet vieux de moins de 20 s n'envoie rien et ne ferme rien (erreur réessayable), puis reprend le jeton reçu. **Cas restants** au §7.

Les deux mineurs demandés sont traités : `ShopCreatePage.test.tsx` recompte les renouvellements après l'attente ; `src/test/render.tsx` abandonne les attentes de nouvelle tentative avec leur test (`render.test.tsx`, rouge avant).

### Tests existants modifiés (la règle change)

Web Locks est désormais simulé dans `src/test/setup.ts` (`locks.ts`), comme dans les navigateurs visés.

| Test | Avant → après | Protection au-delà du délai |
|---|---|---|
| C « 503 : une seule requête » | 1 → 3 envois, session conservée | bornée par R « cinq envois au plus » |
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
| E « envoyé qu'une fois » (2 parcours) | remplacés par 5 parcours ; « sans Web Locks » garde « un seul envoi » | E « au-delà du délai » |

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

Second lot (QA BE-013-b), commit `a473daa`, contre le premier correctif :
```
Tests  4 failed | 47 passed
  × sans Web Locks : un seul envoi, et la session de personne n'est fermée
  × sans Web Locks, envoi d'un autre onglet resté sans réponse
  × stockage qui refuse toute écriture : pas pris pour une déconnexion
  × cette tentative ne part pas dans le test suivant
```
Le troisième était une régression introduite par mon premier jet, jamais commitée dans un `feat` : relire le stockage activement prenait un stockage en lecture seule pour une déconnexion.

Parcours Playwright, **écrits après le code** : rejoués sur une copie d'`origin/main`, 4 échecs sur 5 (le cinquième, sans Web Locks, décrit le comportement inchangé).

## 4. Résultats (VERT), Node 21.0.0

```
npm run test:cov   59 fichiers, 1155 tests verts ; lignes 99,08 %, branches 94,49 %
                   client.ts 99,2 %, resend.ts 100 %, sessionLock.ts 100 %, tokens.ts 95,2 % (lignes)
npm test x3        1155/1155 à chaque passage
npm run lint       OK
npm run typecheck  OK
npm run api:check  OK (schéma inchangé)
npm run build      OK ; index 111,58 Ko + schemas 40,33 Ko gzip (< 200 Ko)
CI=1 npx playwright test                       167 passed
session-reload.spec.ts --repeat-each 20        100 passed
```

Mutations sur `src/api` (16) : toutes détectées, après ajout d'un test pour la seule survivante (session changée pendant l'attente du verrou).

## 5. Contrat d'API

Aucun changement, aucun nouvel appel.

## 6. Écrans et parcours

Aucun nouvel écran. Nouveau message d'erreur (`errors.ts`, avec le bouton « Réessayer » existant). Si la personne touche « Réessayer » après les 35 s, elle arrive à la connexion avec « Votre session a expiré » : le message l'annonce, mais le libellé du bouton ne change pas tout seul à l'échéance.

## 7. Risques nouveaux à faire accepter et cas restants

Risques :
1. **Délai serveur abaissé** (moins de 35 s, 0 compris, ou backend antérieur) : voir §1. Fausses réutilisations, et appareil révoqué. Abaisser le réglage exige de revoir la fenêtre du client.
2. **Horloge reculée entre deux chargements de page**, de moins que le temps écoulé : le client croit être dans la fenêtre et renvoie trop tard. Résultat : reconnexion (comme avant) et une fausse réutilisation. Aucune horloge monotone ne survit au rechargement.
3. **Requête retardée au-delà de 20 s** par un intermédiaire après l'abandon par le navigateur : même résultat.
4. **Quota** : jusqu'à cinq envois par jeton, sur 60 / 15 min par IP (NAT des opérateurs).
5. Le risque du jeton volé (BE-013-b §7) ne change pas, mais les rejeux légitimes deviennent plus fréquents : le compteur `replay_accepted` isole encore moins un vol.

Un seul envoi à la fois n'est **pas** garanti dans ces cas :
- **Sans Web Locks** (Safari avant 15.4, page en HTTP hors `localhost`, verrou refusé) : deux onglets qui lisent le stockage au même instant, avant que l'un ait écrit le marqueur, envoient tous deux. `localStorage` n'offre pas d'écriture atomique. Avec 60 s : deux 200. Avec 0 : appareil révoqué. Aucun renvoi dans ces navigateurs ; un rechargement pendant un envoi affiche une erreur réessayable 20 s, au lieu de fermer aussitôt.
- **Propagation du stockage entre processus** : un onglet qui obtient le verrou pourrait lire encore l'ancien jeton. Il le renverrait dans la fenêtre (accepté avec 60 s, révoquant avec 0). Non observé (20 répétitions à deux onglets sous Chromium), non exclu.
- **Onglet resté sur l'ancienne version** du front pendant la mise à jour : il ne prend pas le verrou.

## 8. Demandes au backend (facultatif, non bloquant)

Communiquer au client le délai de grâce en vigueur (par exemple un entier `refresh_reuse_grace_seconds` dans la réponse de `/auth/verify/` et `/auth/refresh/`). La fenêtre deviendrait `délai - 25 s`, et aucun renvoi ne partirait quand il vaut 0 : les risques 1 disparaîtraient. Rien n'a été inventé côté client.

## 9. Non vérifié

Node 22 (absent de la machine) et CI ; backend réel de bout en bout, dont le cas « délai à 0 » (déduit du code serveur) ; Firefox, Safari, bfcache et appareils réels (veille, onglet gelé) ; horloges réellement réglées (simulées) ; reprise automatique par `refetchOnReconnect` de TanStack Query. Pas d'agent de revue lancé (aucun outil disponible) : relecture et mutations par l'auteur seulement.

## 10. Commits

- `edbd5e0` test(api): reprise d'un renouvellement au sort inconnu (rouge)
- `a473daa` test(api): deux onglets sur le même stockage et réserves QA BE-013-b (rouge)
- `1d2d4b8` feat(api): reprend un renouvellement interrompu (contient aussi le correctif de `render.tsx`)
- `47427c6` test(front): parcours de reprise, session changée pendant l'attente du verrou
- docs(front): handoff, `CLAUDE.md` et statut (ce commit)

Pas de commit `refactor` séparé : l'extraction de `resendDelay` a été faite avant le commit `feat`.
