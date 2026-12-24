# Handoff FE-011 – Écran de connexion pendant un blocage (429)

**Agent :** frontend-react
**Branche :** fix/FE-011-blocage-connexion (depuis `origin/main` 8079a4b, non poussée)
**Statut :** PRÊT POUR QA
**Origine :** `docs/qa/BE-012-a-backend.md`, MAJEUR 2.
**Reprise :** après le rejet `docs/qa/FE-011-front.md` (voir §7, qui fait foi pour les résultats).
**Contrat d'API :** inchangé, aucune demande au backend (`npm run api:check` sans écart).

## 1. Critères d'acceptation
Tests dans `frontend/src/features/auth/LoginBlocked.test.tsx` ; parcours dans `frontend/e2e/login-blocked.spec.ts`.

| Critère | Test |
|---|---|
| Le 429 de la vérification affiche le délai, sans inviter à redemander un code | « affiche le délai, désactive vérification et renvoi… » (parcours SMS et « J'ai déjà un code ») |
| Vérification et renvoi désactivés pendant le délai, puis actifs | idem ; « reste juste au retour d'un onglet en arrière-plan… » ; « se débloque aussi sans changement d'onglet » |
| Sans `Retry-After` exploitable : message générique | « Retry-After absent / illisible / nul » |
| Annonce aux lecteurs d'écran, pas à chaque seconde | « n'est annoncé qu'une fois… » ; axe dans le premier test et dans Playwright |
| Changer de numéro reste possible | « laisse changer de numéro… » ; « revenir au numéro bloqué… » (3 formats) ; « garde le blocage après avoir quitté l'écran » |
| 401, 503, hors ligne inchangés ; 429 de la *demande* de code distinct | « Les autres réponses ne bloquent rien » (4 tests) |
| Code de l'équipe | « Code donné par l'équipe pendant le blocage » (4 tests) |
| 48 px, police agrandie à 360 px | Playwright « écran bloqué à 360 px » (16 et 32 px, thèmes clair et sombre) |

## 2. Preuve de l'échec initial (ROUGE, commit b503a6d)
Le problème, constaté à la lecture par la QA, est reproduit : après le 429, vérification et renvoi restaient actifs.
```
× 429 à la vérification (parcours sms) > affiche le délai, désactive vérification et renvoi…
× 429 à la vérification (parcours direct) > affiche le délai, désactive vérification et renvoi…
× Délai de blocage > reste juste au retour d'un onglet en arrière-plan…
× Délai de blocage > n'est annoncé qu'une fois…
× Délai de blocage > Retry-After absent | illisible | nul
× Blocage et numéro > revenir au numéro bloqué (3 formats)
× Blocage et numéro > garde le blocage après avoir quitté l'écran de connexion
× Code donné par l'équipe pendant le blocage (4 tests)
Test Files  1 failed (1)
     Tests  15 failed | 6 passed (21)
```
Les 6 tests verts dès le départ sont des garde-fous (autres erreurs, autre numéro, attente d'un déblocage déjà vrai sans blocage).

Test corrigé après le rouge : « garde le blocage après avoir quitté l'écran » cherchait le lien « Profil » dans la navigation basse ; il est dans l'en-tête. L'assertion n'a pas changé.

Le parcours Playwright a été écrit après le code. Il n'a donc pas de preuve rouge.

## 3. Résultats de la première livraison (remplacés par le §7)
| Vérification | Résultat |
|---|---|
| `npx vitest run --coverage` | 57 fichiers, 1078 tests passés ; couverture globale 99,08 %, `features/auth` 100 % des lignes |
| `npm run lint` / `typecheck` / `api:check` | sans erreur |
| `npm run build` | OK ; `index` 110,46 Ko + `schemas` 40,33 Ko gzip, `LoginPage` 2,58 Ko |
| `CI=1 npx playwright test` | 154 passés (serveurs lancés par Playwright, ports libres au départ) |

Node 21.0.0 (le projet demande Node 22, absent de la machine).

## 4. Écran
- Message sous le champ du code : « Trop d'essais. Réessayez dans 15 minutes. Un nouveau code par SMS ne lève pas ce blocage. » ; le temps restant se met à jour (minutes, puis secondes sous la minute).
- « Se connecter » et le renvoi par SMS sont désactivés ; « Changer de numéro » reste actif.
- À l'étape du numéro, saisir le numéro bloqué affiche le même message et désactive « Recevoir le code » ; « J'ai déjà un code » reste actif.
- À l'échéance : « Vous pouvez réessayer. »

## 5. Choix à vérifier
1. **Code de l'équipe (signalé).** La génération d'un code depuis l'admin efface les compteurs par numéro (`BE-012-a.md` §6, `services._store_admin_code` → `verify_quota.reset_number`). L'écran ne peut pas le savoir. Pendant le blocage, un bouton « L'équipe m'a donné un nouveau code » rouvre donc la saisie, **mais pas le SMS**. C'est un écart volontaire au critère « vérification désactivée pendant le délai » : sans lui, la personne attendrait jusqu'à 15 minutes avec un code valide. Le serveur reste juge : 429, le blocage revient ; 401 ou 403, il est levé ; 503 ou réseau, on peut réessayer.
2. **Quota global de l'IP.** Il n'est pas levé par le code admin, et le client ne distingue pas les deux 429. Le bouton peut alors ramener un 429. Un essai par appui sur le bouton ; d'après la QA (MINEUR 3), un essai refusé consomme une unité du quota de l'IP.
3. **Sans `Retry-After` exploitable**, attente de 60 s avec message générique : assez court pour ne pas enfermer la personne. Au-delà d'une heure, le délai est borné à une heure. Ces deux durées sont des choix du frontend, pas du contrat.
4. **Mémoire seulement.** Le blocage survit à la navigation, pas au rechargement ni à un autre onglet (un numéro ne va pas dans le stockage). Le serveur répond alors 429 et l'écran se rebloque.
5. **Numéro** reconnu par ses 9 derniers chiffres.
6. **Annonce** : un paragraphe `role="alert"` réservé aux lecteurs d'écran, figé à son apparition puis vidé après 3 s ; le texte visible, qui change, est hors zone vivante.
7. **Horloges.** Le temps écoulé retient, à chaque lecture, la plus avancée de `Date.now()` (compte la veille) et `performance.now()` (ignore les réglages). Une horloge avancée débloque plus tôt : le serveur répond de nouveau 429.

## 6. Points ouverts et non vérifié
- Aucun essai avec un vrai lecteur d'écran, un vrai backend, un vrai code admin ni un appareil réel.
- `CodeStep` (`LoginPage.tsx`) était déjà long et a grandi ; un découpage serait utile.
- En émulation mobile à police doublée, l'en-tête (défaut connu, hors périmètre) élargit la page à 574 px et décale les clics de Playwright : ces tests activent les boutons au clavier.
- Aucune revue par un agent de relecture séparé avant la QA.

## 7. Corrections après le rejet QA

| Constat | Correction | Test (`LoginBlocked.test.tsx`) |
|---|---|---|
| BLOQUANT 1, message zod en anglais | `defaultValues: { code: '' }` sur le formulaire du code | « Entrée sur le champ vide reste en français » (SMS et direct) ; le test de la QA passe aussi (copie temporaire, `qa_scratch/` non modifié) |
| MAJEUR 1, horloge reculée | compte à rebours sur deux horloges (§5.7), jamais plus que le délai imposé | « horloge de l'appareil » (reculée, reculée puis veille, avancée, figée) ; veille seule : « au retour d'un onglet en arrière-plan » ; Playwright « horloge de l'appareil reculée » |
| MINEUR 1, focus perdu | au blocage, focus sur le champ du code ; idem après « Garder mon code » | « au 429, le focus revient au champ » ; « Garder mon code… » ; Playwright |
| MINEUR 2, message lu deux fois | annonce vidée après 3 s ; message retiré de la description du champ (il reste sur « Se connecter ») | « l'annonce se vide ensuite » |
| MINEUR 3, étape du numéro | message ordinaire (sans « Saisissez le code »), consigne incluse dans l'annonce | « à l'étape du numéro… » |
| MINEUR 4, `Retry-After` démesuré | borné à une heure | « Retry-After démesuré » (3 valeurs) |
| MINEUR 5, comportements sans test | tests ajoutés | « Levée du blocage » (403, succès, échéance, 60 s) |
| MINEUR 6, second 429 | « Trop d'essais. Votre code n'a pas été lu. Réessayez dans … S'il ne marche plus, rappelez l'équipe. » | « un second 429 dit que le code… » |

Aucun constat n'est laissé de côté.

**Autres formulaires (cause du BLOQUANT).** `resetField` ou `reset` sans valeur par défaut : aucun autre cas. Le formulaire du numéro n'a pas de `defaultValues` mais n'est jamais réinitialisé ; `ShopForm` et `ProfileForm` en ont. Rien à signaler hors périmètre.

**Preuve rouge** (avant correction) :
```
× Entrée sur le champ vide reste en français (sms, direct)
× un second 429 dit que le code de l'équipe n'a pas été lu
× reculée d'une heure… | reculée, puis appareil en veille… | figée ou corrigée en continu…
× Retry-After démesuré (3 valeurs)
× au 429, le focus revient au champ (sms, direct) | « Garder mon code »…
× l'annonce se vide ensuite… | à l'étape du numéro…
Tests  14 failed | 26 passed (40)
Playwright : 1 failed (horloge reculée, focus « inactive ») | 6 passed
```
Les tests « Levée du blocage » et « horloge avancée » passaient d'emblée (comportements existants). Pour les quatre premiers, preuve par mutation : retrait du 403, de la levée au succès, de `clearExpired`, puis 60 s ramenées à 1 s ; chaque mutation fait échouer son test, et lui seul. Le test « connexion réussie » avait une course (clic sur « Profil » avant le retour à l'accueil), corrigée avant ces mutations.

**Résultats réels** (Node 21.0.0, Node 22 absent) :

| Vérification | Résultat |
|---|---|
| `npm test` | 57 fichiers, 1097 tests passés |
| `npx vitest run --coverage` | 1097 passés ; 99,06 % des lignes, `features/auth` 100 % des lignes |
| `npm run lint`, `typecheck`, `api:check` | sans erreur |
| `npm run build` | OK ; `index` 110,62 Ko + `schemas` 40,33 Ko + CSS 3,32 Ko gzip |
| `CI=1 npx playwright test` | 155 passés |
| `LoginBlocked.test.tsx` | 5 passages de suite, 40 sur 40 |

**Reste ouvert** : le quota de l'IP consommé par les essais refusés (backend, MINEUR 3 de BE-012-a) ; le délai démesuré d'un 429 à la *demande* de code n'est pas borné (message préexistant) ; horloge reculée et veille dans un même intervalle sans lecture : cette veille n'est pas comptée, l'attente reste au plus égale au délai imposé ; rien n'a été essayé avec un vrai lecteur d'écran ni sur un appareil réel.
