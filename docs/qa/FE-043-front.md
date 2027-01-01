# Rapport QA FE-043 – front

**Date :** 2027-01-01
**Commit examiné :** 568138a (base 6980d99)
**VERDICT : REJETÉ**
BLOQUANT : 3 · MAJEUR : 5 · MINEUR : 10

La mécanique (accord, erreurs, garde de validation, archive, hors ligne) est solide et les suites sont vertes. Le rejet porte sur la vérité de deux phrases de la politique et sur l'impression du projet.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Pages, configuration, archive, liens | bd939f8 | 8b19907 | oui |
| Demande d'accord, mise à jour, accord de vitrine | b18847c | fff9a76 | oui |
| « 1er » du mois | 894d8b6 | c62a691 | oui |
| Journal de l'équipe | 97d96c9 | 50f3ee0 | oui |
| Parcours e2e et CSS d'impression / 200 % | d4aa0b9 (dans le même commit que 23 lignes de CSS) | - | non (m1) |
| Liens avant la case, alignement | aucun | fc6612b, 960ceaf | correctifs de mise en page |

Preuve d'échec initiale présente et cohérente : oui, résumée dans la passation (modules absents). Je n'ai pas rejoué les anciens commits.

Tests modifiés après l'implémentation, relus un par un : corrections de test (simulations de référentiels, clic oublié, typage) sauf deux assertions affaiblies (m2). `AppShell.test.tsx` : l'assertion « pas de pied de page » est remplacée par le contenu exact du pied de page, justifié. `login-blocked.spec.ts` : fenêtre agrandie pour axe, aucun contrôle retiré. Aucun `skip`, `only` ni `xfail`.

## 2. Résultats automatiques (conteneur `fe043-node`, après `/opt/sync.sh`)

| Vérification | Commande | Résultat |
|---|---|---|
| Tests ciblés | `vitest run src/features/legal src/config` | 9 fichiers, 119 verts |
| Tests + couverture | `npm run test:cov` | 95 fichiers, 1 869 verts ; lignes 99,22 %, branches 95,03 % |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Client d'API | `npm run api:generate` puis `cmp` | identique |
| Playwright complet | `npx playwright test` | **364 verts, 1 échec** : `gestion-realisations.spec.ts:127` |
| Instabilité, base 6980d99 | même test, `--repeat-each=15` | 2 échecs sur 15 : présente avant FE-043 |
| Instabilité, HEAD | `--repeat-each=15` puis `5` | 0 sur 15, 1 sur 5 |
| Bundle | `npm run build`, gzip -9 | 118 062 o de JS, 3 530 o de CSS ; textes en chargement différé et précachés |
| `__LEGAL_PREVIEW__` | `grep -r` sur `dist/` | absent ; présent dans `dist-demo/` comme prévu |
| Lighthouse, `npm audit` | - | non lancés (`audit` appelle le réseau) |
| Backend, schemathesis | - | non lancés : aucun fichier backend ni contrat modifié |

### Mutations (copie hors worktree, `src/features/legal` + `src/config`)

10 détectées sur 12 : `published` ignoré (1 échec), égalité de version (4), informations complètes (2), projet proposable (2), case non décochée après 409 (1), réponse perdue tenue pour un refus (4), version de vitrine non montrée (3), case de vitrine non décochée (3), page déjà admise (1), validation conjointe (2). **Survivantes :** case liée aux textes affichés (m3), garde `busy` du double appui (m4).

## 3. Couverture des critères d'acceptation

| Critère | Test | OK |
|---|---|---|
| 1. Pages publiques, liens, hors ligne | `LegalPage.test`, `legalLinks.test`, `legal.spec.ts` | oui |
| 2. Projet signalé, impression comprise | `legal.spec.ts` (bandeau visible seulement) | **non** (B3) |
| 3. Textes fidèles au code | relecture | **non** (B1, B2, M1 à M3) |
| 4. Fichier unique, « à compléter », validation refusée | `config/legal.test.ts` | oui |
| 5. Version et archive | `archive.test.ts` | oui (m5) |
| 6. Demande d'accord | `ConsentPage.test`, `updateApp.test`, `legal.spec.ts` | oui (m3, m6) |
| 7. Lire, sortir, supprimer ; case non cochée ; retour | `ConsentPage.test` | oui |
| 8. Accord de la vitrine | `publicProfileConsent.test` | oui à la lettre (M4) |
| 9. 360 / 1280, thèmes, clavier, 200 %, bundle | `legal.spec.ts` | oui |

## 4. Problèmes

Chemins sous `frontend/src/features/legal/` sauf mention.

### [BLOQUANT] B1 – « Effacée au bout de 48 heures » : faux, jusqu'à environ 72 heures
- **Où :** `texts/privacy.json:59` ; cause : `backend/apps/shops/audience.py:111`.
- **Observé :** `pipe.expire(key, KEEP_SECONDS)` sans `nx` : chaque nouveau visiteur relance les 48 h de tout l'ensemble du jour. Une empreinte posée à 00 h 00, sur une vitrine qui reçoit encore un visiteur à 23 h 59, reste près de 72 h. L'empreinte vient du compte ou de l'IP et du navigateur.
- **Attendu :** ce que le code fait (« au plus trois jours »), ou un correctif backend qui fixe l'échéance à la première visite, puis le texte actuel.
- **Reproduire :** lecture de `record_interaction` (non exécuté). Le commentaire du module backend dit la même chose, à tort.
- Touche aussi « IP gardée deux jours au plus, sous forme d'empreinte » (`privacy.json:38`).

### [BLOQUANT] B2 – « Après une demande jamais confirmée », l'empreinte ne reste pas
- **Où :** `texts/privacy.json:122` ; passation, « Affirmations » et « Écarts » n° 1.
- **Observé :** `Transaction.transition_to(EXPIRED)` vide `client_phone_hash` (`backend/apps/trust/models.py:145-147`). Tous les chemins vers `expired` passent par cette méthode, dont `expire_transactions` (planifiée) et l'effacement de compte. Une demande jamais confirmée expire à 24 h.
- **Attendu :** retirer « ou après une demande jamais confirmée » (au plus : « gardée le temps de la demande, 24 heures environ »). Retirer le constat n° 1 de la passation.
- **Reproduire :** tests existants `backend/apps/trust/tests/test_sms_lifecycle.py:131`, `test_sms_initiate.py:208`, `test_sms_confirm.py:129` (lus, non relancés).
- **Constat développeur n° 1 : infirmé.** `_SETTLED` ne concerne que l'effacement à 30 jours des passages confirmés ou annulés.

### [BLOQUANT] B3 – Imprimé, le projet n'est signalé que sur la première page
- **Où :** `Legal.module.css:76-88`, `LegalPage.tsx`.
- **Observé :** `/confidentialite` en A4 donne 4 pages. « Projet, non validé » et « Projet de version » ne figurent que sur la page 1. Les pages 2 et 3 n'ont aucune marque et aucun « à compléter » : remises seules, elles passent pour définitives.
- **Attendu :** aucune page imprimée ne peut passer pour définitive (mention répétée sur chaque page).
- **Reproduire :** `npm run build && vite preview`, puis `page.pdf({ format: 'A4' })` avec Playwright, ou Ctrl+P.

### [MAJEUR] M1 – Durée de l'adresse IP affirmée sans moyen de le savoir
- **Où :** `texts/privacy.json:38`.
- **Observé :** « utilisée et gardée deux jours au plus ». La passation dit elle-même que les journaux du serveur frontal ne sont pas décrits, faute de configuration de production. La phrase n'est pas limitée à l'application (celle sur le masquage, juste avant, l'est).
- **Attendu :** « Pour limiter les abus, l'application garde... », et le délai corrigé selon B1 ; journaux du serveur à compléter avant validation.

### [MAJEUR] M2 – Suppression de compte : liste de ce qui reste incomplète et trop rassurante
- **Où :** `texts/privacy.json:136` et `:35`.
- **Observé :** « Restent, sans votre nom ni votre numéro : ... le journal des SMS ». Ce journal garde l'empreinte du numéro et ses deux derniers chiffres (`backend/apps/core/models.py`, `SmsLog`), sans aucune purge : qui a la clé peut retrouver les envois d'un numéro donné. Restent aussi, sans être cités : les traces des codes d'équipe (empreinte, deux chiffres, motif libre, 12 mois), les appareils (identifiant, dates ; `anonymize_account` ne vide que le nom et les jetons), les signalements, les notes de modération. La ligne 35 ne cite pas l'empreinte gardée avec un code d'équipe.
- **Constat développeur n° 2 : confirmé.** Aucun code ne supprime de `SmsLog` (administration en lecture seule, aucune tâche planifiée).
- **Attendu :** dire que le journal des SMS et les traces de codes gardent une empreinte du numéro et ses deux derniers chiffres ; compléter la liste.

### [MAJEUR] M3 – Les conditions annoncent un signalement que l'application ne propose pas
- **Où :** `texts/terms.json:50`.
- **Observé :** « Une vitrine, une annonce ou un avis peut être signalé à l'équipe ». Aucun écran ne le permet (aucun appel à l'API des signalements dans `frontend/src`). La politique dit de ces fonctions « pas encore à l'écran », les conditions ne le disent pas ici.
- **Attendu :** le dire, ou indiquer le moyen réel (contact de l'équipe).

### [MAJEUR] M4 – Vitrine créée sans preuve d'accord, alors que la preuve était possible
- **Où :** `legalApi.ts:26-38`, `frontend/src/features/shop/ShopCreatePage.tsx:106`.
- **Observé :** trois sondes (copie hors worktree), version publiée identique à celle affichée et texte validé :
  1. `GET /legal/` lent (4 s), envoi avant la réponse : champ absent ;
  2. lecture en échec à l'arrivée, serveur rétabli avant l'envoi : champ absent, une seule lecture, aucune relance ;
  3. après un 409 avec une version absente de l'application, le message demande une mise à jour, puis un second appui crée la vitrine sans le champ (`["2027-01-01", null]`).
- **Attendu :** à l'envoi, attendre la version en ligne (relire si absente). Pour le cas 3, suivre le choix du serveur (BE-075 § 7.4 : pas de vitrine) et proposer la mise à jour, ou le faire trancher par le responsable.
- **Avis sur le choix du développeur :** il respecte la lettre du critère 8 mais perd définitivement la preuve, aucune autre route n'enregistrant cet accord. Acceptable seulement tant que rien n'est publié ou quand la lecture échoue après un essai fait à l'envoi. À corriger avant de poser `LEGAL_PUBLIC_PROFILE_VERSION`.

### [MAJEUR] M5 – « Aller au contenu » masque du texte à l'impression
- **Où :** `Legal.module.css:76-81` (le lien d'évitement `AppShell.tsx:88` n'est pas masqué).
- **Observé :** le lien est imprimé en bas des pages 1 à 3, par-dessus une ligne : « Les numéros sont masqués... », « Lors d'une visite de vérification... », « numéro gardé pour envoyer un solde... » sont illisibles en partie.
- **Attendu :** lien masqué à l'impression ; test qui le vérifie. Même reproduction que B3.

### [MINEUR]
- **m1** – d4aa0b9 : 23 lignes de CSS livrées dans un commit `test(e2e)`.
- **m2** – `ConsentPage.test.tsx:179` : « aucune lecture » sur les pages publiques devient « aucun envoi », pour `/`, `/aide` et `/conditions` aussi, alors que seul `/vitrines` le justifie. La case non cochée n'exige plus le rôle d'alerte.
- **m3** – `ConsentForm.tsx:16-19` : aucun test ne casse si la case reste cochée quand les textes changent par une simple relecture du profil (sans 409).
- **m4** – `useAcceptance.ts`, `exclusively` : la garde `busy` n'est couverte par aucun test (le bouton désactivé suffit au test).
- **m5** – `snapshot.ts:50-62` : retirer à la fois une archive et sa ligne d'`index.json` passe sans alerte ; seul l'historique git le voit.
- **m6** – Publication : l'application ne connaît qu'une version par texte. Entre le déploiement du front et la pose des réglages (ordre conseillé par la passation), un compte qui doit encore accepter l'ancienne version voit « Mettez l'application à jour » sur toutes ses pages privées, sans que la mise à jour serve. Il peut se déconnecter ou supprimer son compte. Même chose si une version est validée côté serveur et encore en projet dans l'application.
- **m7** – `terms.json:30-32` : « Gardez vos codes pour vous » alors que le code de passage se dicte au commerçant. « L'équipe ne le demande jamais » et « les conditions d'un paiement seront ajoutées » (`:74`) sont des engagements, pas des faits du code.
- **m8** – `terms.json:80` « à tout moment » : un compte suspendu ne peut plus se connecter, donc pas supprimer son compte ; renvoyer vers le contact.
- **m9** – Omissions utiles : une personne sans compte dont le commerçant saisit le numéro reçoit aussi un SMS de solde, sans moyen de refus à ce jour ; « Qui reçoit quoi » ne cite ni le commerçant (cité plus haut) ni l'ambassadeur, qui voit le nom, l'état et le quartier de la vitrine inscrite avec son code ; rien ne dit que compte et vitrine sont gardés sans limite tant qu'on ne les supprime pas.
- **m10** – `LegalGate.tsx` : si le profil arrive tard (réseau lent), une page déjà utilisée est retirée au profit de `/accord`, saisie perdue.

## 5. Affirmations vérifiées et justes

Numéro chiffré et empreinte ; champs du compte ; accords gardés sans IP ni appareil ; journal d'audit sans modification ni suppression ; photos réencodées sans métadonnées, original supprimé après traitement, miniatures publiques, 7 jours (défaut) avec tâche planifiée ; totaux par jour ; position non envoyée par « Près de chez moi » ; contenu du passage ; fichier clients (nom, deux chiffres, dernier passage, solde) ; 12 mois, 90 jours, 25 h, 30 jours avec leurs tâches ; carte sans compte supprimée après inactivité ; aucun paiement à l'écran ; stockage du navigateur (clés `boutik224.*`, ni numéro ni donnée du compte) ; aucune dépendance de publicité ou d'audience ; devenir pro sans validation.

Autres points demandés :
- `published` faux : rien n'est demandé, aucun envoi ; une lecture du profil peut s'ajouter sur une page privée, une lecture de `/legal/` à la création de vitrine.
- Demande d'accord : aucune boucle trouvée ; textes en attente et versions montrées seulement ; changement de compte : l'arbre entier est remonté (`AppProviders`), la case ne passe pas d'un compte à l'autre ; deux onglets : le serveur ignore un document déjà couvert. Un administrateur qui n'utilise que l'admin Django n'est jamais interrogé.
- Garde de validation : un texte incomplet reste un projet à l'écran même marqué validé ; pas de contournement par erreur trouvé. Aucune information inventée dans les champs inconnus.
- Bandeau et version : corrects à l'écran (capture à 360 px regardée).

## 6. Non vérifié

Vrai backend, appareil réel, lecteur d'écran, Lighthouse, `npm audit`, réglages et journaux de production, règle de purge `uploads/` hors développement, relecture juridique. Les captures e2e à 200 %, sombre et 1280 px n'ont pas été regardées une à une (seules les assertions ont tourné). B1 et B2 reposent sur la lecture du code backend.

## 7. Tâches de suivi proposées

- Backend : échéance fixe des empreintes de visite (B1) et correction du commentaire.
- Backend : purge de `SmsLog`, durée des preuves d'accord et des sauvegardes.
- Après la fusion de FE-049 : relire les deux textes et raccorder `useDoubt`.
