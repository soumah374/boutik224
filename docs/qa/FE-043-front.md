# Rapport QA FE-043 – front

**Date :** 2027-01-01
**Commit examiné :** 6efc108 (FE-049 fusionnée en 73865b2) ; première revue : 568138a
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 5

Détail dans la section « Contre-revue du 2027-01-01 », en fin de rapport. Ce qui précède cette section est la première revue (REJETÉ, 3 / 5 / 10 sur 568138a), gardée telle quelle.

## Première revue (568138a) : REJETÉ, 3 BLOQUANT, 5 MAJEUR, 10 MINEUR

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

---

## Contre-revue du 2027-01-01 (commit 6efc108)

**VERDICT : APPROUVÉ** (BLOQUANT 0, MAJEUR 1, MINEUR 5). Les textes restent des projets : l'approbation ne vaut pas validation juridique, ni autorisation de publier une version.

### Chiffres

| Vérification | Où | Résultat |
|---|---|---|
| CI du frontend, Vitest et couverture | run 53104542141 | 98 fichiers, 2 052 tests verts ; lignes 99,21 %, branches 94,82 % |
| CI du frontend, Playwright | même run | 392 verts |
| `frontend-ci-ok`, `backend-ci-ok` | PR | verts (aucun fichier backend ni contrat modifié) |
| Tests ciblés (legal, config, shop, auth, help) | `fe043-node` | 43 fichiers, 938 verts |
| Lint, typage, client d'API, build | `fe043-node` | sans erreur, client identique |
| Bundle gzip -9 | `dist/` | 121 053 o de JS, 3 530 o de CSS |
| `__LEGAL_PREVIEW__` | `dist/` | absent |

Vitest complet et Playwright non relancés en local (consigne). Lighthouse, `npm audit`, vrai backend et appareil réel : non vérifiés.

### Points de la première revue

| Point | État | Preuve |
|---|---|---|
| B1, durée des empreintes de visite | corrigé | « trois jours au plus », conforme à `audience.py:111` inchangé |
| B2, demande non confirmée | corrigé | « elle expire et cette empreinte est effacée », `trust/models.py:145-147` |
| B3, « Projet » à l'impression | corrigé | PDF réels lus : confidentialité 6 pages et conditions 2 pages en A4, confidentialité 33 pages en A5 à 200 % ; mention sur chacune, rien de recouvert |
| M1, durée de l'IP | corrigé | aucune durée affirmée ; journaux de l'hébergement à compléter |
| M2, liste de ce qui reste | corrigé | journal des SMS, traces de codes, appareils, signalements, notes cités |
| M3, signalement | corrigé | « pas encore de bouton », renvoi vers l'aide |
| M4, vitrine sans preuve | corrigé pour un client ; reste le cas N1 | tests, sondes (lecture lente, double appui et Entrée : un envoi ; 409 version : case décochée, second appui sans envoi), mutations |
| M5, « Aller au contenu » imprimé | corrigé | absent des PDF |
| m1, CSS dans un commit `test` | non corrigé (historique) | d4aa0b9 ; les commits suivants respectent test puis feat/fix ; c793203 (espacement) sans test |
| m2, assertions affaiblies | corrigé | aucune lecture sur `/`, `/aide`, `/conditions` ; rôle d'alerte rétabli |
| m3, case liée aux textes | corrigé | mutation détectée (1 échec) |
| m4, garde du double appui | corrigé | mutation détectée (1 échec) |
| m5, archive et index retirés ensemble | corrigé | liste `published` en configuration, `archive.test.ts:83-92` |
| m6, « Mettez à jour » sans issue | corrigé | « Continuer pour le moment », sans envoi (e2e et tests) |
| m7, codes et promesses | corrigé | phrases reformulées ou retirées |
| m8, compte suspendu | corrigé | renvoi vers « Aide et contact » |
| m9, omissions | corrigé | SMS sans compte, commerçant, ambassadeur, conservation du compte |
| m10, profil tardif | corrigé pour une saisie | mutation détectée |

### Textes, FE-049 comprise

Aucune affirmation fausse trouvée. Points revérifiés dans le code : renouvellement du QR (`useQr.ts:48`, lien court inchangé, les deux fermés hors ligne), mise en ligne par le propriétaire sans validation, cartes inactives (`reward_services.py:129-165`), effacement des empreintes de passage (`trust/services.py:399-427`). Les textes ne parlent pas de l'e-mail.

**Index des échecs de vérification** (`backend/apps/accounts/verify_quota.py:36-41`) : confirmé, `expire` sans `nx` réarme la durée, et à chaque tentative de vérification, pas seulement aux échecs. L'ensemble porte des empreintes du numéro et de l'IP, sans durée bornée tant que les tentatives continuent. La politique ne donne aucune durée pour ces empreintes : elle n'affirme pas le contraire. Suivi backend.

### Création de vitrine, numéro retenu, fusion

- Lecture lente, en échec, hors ligne, 409, version absente ou différente : rien n'est créé sans preuve, la saisie reste. « Rien de publié » : envoi sans le champ, comme prévu.
- Page quittée pendant la vérification : la demande part quand même, comme tout envoi déjà demandé.
- « Continuer pour le moment » : n'accepte rien, pas de boucle, tenu en mémoire.
- Numéro retenu : aide puis conditions puis confidentialité puis retour, et retour du navigateur : retrouvé (sondes) ; oublié en allant ailleurs (test).
- FE-049 : rien de perdu constaté (diff avec de550f6, CI verte).

### Tests

Aucun `skip` ni assertion métier affaiblie dans les tests Vitest ; les attentes inversées de `publicProfileConsent.test.tsx` suivent la décision du coordinateur. Seule exception, N3. Mutations : 12 détectées sur 13 (copie hors worktree) ; survivante : N4.

### Nouveaux points

#### [MAJEUR] N1 – Un professionnel sans vitrine la crée sans preuve d'accord
- **Où :** `frontend/src/features/shop/ShopCreatePage.tsx:64` (`presenting` vaut « rôle client ») puis l'envoi dans `save`.
- **Observé :** version publiée, compte `pro` sans vitrine : ni case, ni lecture de `/legal/`, `POST /shops/` part sans le champ et le serveur l'accepte (`shops/services.py:190-205`).
- **Attendu :** décision « jamais sans preuve » : case et preuve pour toute création, quel que soit le rôle.
- **Atteignable :** l'équipe peut donner le rôle `pro` à la main (`accounts/team_services.py:256`, `PUBLIC_ROLES_SET_BY_HAND`).
- **Reproduire :** sonde MSW avec `me.role = 'pro'` sur `/vitrine/nouvelle` (envoi `[null]`, 0 lecture).
- **À corriger avant de poser `LEGAL_PUBLIC_PROFILE_VERSION`.**

#### [MINEUR]
- **N2** – Les textes ne disent pas qu'une vitrine en ligne ne peut pas être retirée par son propriétaire, sauf en supprimant le compte (`shops/models.py:43-45`).
- **N3** – `frontend/e2e/legal.spec.ts`, test d'impression : les assertions « en-tête masqué » et « navigation masquée » ont été retirées, avec la capture. Les PDF lus n'en montrent pas.
- **N4** – `app/services.ts:89-90` : aucun test ne casse si le report n'est plus oublié au changement de session (effet limité : la clé porte l'identifiant du compte).
- **N5** – `ShopCreatePage.tsx`, « Mettre à jour » : le rechargement perd la saisie. L'écran le dit ; c'est un appui volontaire.
- **m1** (reporté de la première revue).

### À ajouter aux textes à la fusion de BE-014-a (e-mail)

Adresse facultative, chiffrée avec une empreinte ; code par SMS, e-mail ou les deux ; fournisseur d'e-mails destinataire ; adresse en attente gardée 5 minutes ; ancienne adresse gardée chiffrée jusqu'à l'avertissement, et sans purge planifiée s'il échoue ; effacement à la suppression ; « Vos choix » : ajouter, changer, retirer l'adresse. La phrase « reçu par SMS ou donné par l'équipe » et le résumé « Votre numéro de téléphone suffit » sont à relire.

### Décisions pour le responsable

1. Publication : renseigner `config/contact.ts` (vide : « Aide et contact » n'offre aujourd'hui aucun moyen ; seul un test bloque la validation) et les champs « à compléter », dont les durées des journaux et du journal des SMS ; relecture juridique.
2. N1 : corriger avant de publier la version de l'accord professionnel.
3. N5 : accepter la perte de saisie à la mise à jour, ou la faire conserver.
4. Création bloquée quand `/legal/` est illisible, même si rien n'est publié : confirmé par la décision du coordinateur.
5. N2 : le dire dans les textes, ou prévoir le retrait d'une vitrine.
