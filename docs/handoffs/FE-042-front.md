# Handoff FE-042 – Aide et contact

**Branche :** feat/FE-042-aide-et-contact (depuis main 191a8e1). Non poussée.
**Statut :** PRÊT POUR PR (revue approuvée ; points restants traités, le §10 prime sur les paragraphes précédents)
**Règles :** `docs/tasks/FE-042.md`. Aucun changement d'API ; client régénéré à l'identique.

## 1. Écrans et parcours

| Écran | Changement |
|---|---|
| `/aide` (nouvelle) | Consigne sur le code, sommaire, 20 questions repliées en 5 sujets, contact |
| `/connexion` | « Aide » à droite des étapes : vers `#se-connecter` au numéro, `#code-non-recu` au code |
| `/` | « Aide et contact » à côté de « Découvrir Boutik224 » |
| `/profil` | Bouton « Aide et contact », hors ligne compris |
| Refus de création de vitrine (ambassadeur, remis en client, désactivé, autre) | Bouton « Aide et contact » vers `#contact`, devenu l'action principale. Rien pour un compte de l'équipe, dont le message ne renvoie à personne |

Code : `src/features/help/`, `src/config/contact.ts`, `src/config/contactFormat.ts` (contrôle, hors bundle), textes `help.*` de `fr.json`.

Chaque question est un `<details>` natif, avec un lien « Lien de cette réponse » (`/aide#<ancre>`). Les ancres sont dans `features/help/topics.ts` : à ne pas renommer une fois partagées.

## 2. Où mettre les coordonnées

Un seul fichier, `frontend/src/config/contact.ts` :

| Champ | Format |
|---|---|
| `whatsapp` | mobile : `+224` puis 9 chiffres commençant par 6, sans espace |
| `phone` | `+224` puis 9 chiffres commençant par 6 ou 3, sans espace |
| `email` | l'adresse seule |
| `hours` | liste de `{ from, to, open, close }` : jours `mon` à `sun` (le même deux fois pour un seul jour), heures `HH:MM`, heure de Conakry |

Les quatre sont vides. Un champ vide masque son bouton ; sans WhatsApp, appel ni e-mail, la page dit « Les contacts de l'équipe arrivent bientôt » et n'affiche pas les horaires. `npm test` (`contact.test.ts`) refuse une valeur mal écrite. Il faut reconstruire et redéployer après modification.

Le message WhatsApp est fait de textes fixes : « Bonjour, j'ai une question sur Boutik224. Sujet : … ». Le sujet vient d'une liste (celui de la réponse ouverte, modifiable, sinon « Autre question »).

## 3. Critères -> tests

`H` = `src/features/help/HelpPage.test.tsx`, `C` = `src/config/contact.test.ts`, `E` = `e2e/help.spec.ts`.

| Critère | Tests |
|---|---|
| 1. Page publique, sans appel, hors ligne, points d'entrée | H « sans appel d'API », « y aller » ; E « hors ligne », « depuis la connexion », « depuis le bas de l'accueil » |
| 2. Questions, clavier, lien direct | H « la page » ; E « au clavier », « un lien direct » |
| 3. Contact configurable, format | H « contact » ; C |
| 4. WhatsApp sans donnée personnelle | H « message WhatsApp » |
| 5 et 6. Code, signalement, suppression | H « ce qui est dit » (la vérité des textes demande aussi une relecture humaine) |
| 7. Mise en page et accessibilité | H (axe) ; E (axe, débordement, mots coupés, cibles, 200 %, thèmes) |

## 4. Preuve de l'échec initial (ROUGE)

Sur 0b0d989, avec des bouchons posés dans la seule copie du conteneur (configuration vide, contrôle qui ne dit rien, page vide, route absente) :

```
vitest run src/features/help src/config/contact.test.ts : 42 échecs, 3 réussites (45)
playwright test e2e/help.spec.ts                        : 11 échecs
```

Les 3 réussites sont des gardes déjà vraies (fichier vide bien écrit, valeurs bien écrites, pas de lien d'aide pour un compte de l'équipe).

Trouvé ensuite par les tests en place : placé en bas de la carte de connexion, le lien d'aide tombait sous le doigt après « J'ai un code de l'équipe » (412 x 800, `login-code-taps.spec.ts`, 6 échecs) et un double toucher quittait la saisie. Il est maintenant en haut, sans hauteur ajoutée.

Tests modifiés : `HomePage.test.tsx` (deux liens au lieu d'un). Dans les nouveaux tests : nom du lien de connexion, motif « imprimer » (il rejetait « affiche son état »), contrôle axe sur la page entière (la navigation collée recouvrait une question). Le test « aller lire l'aide ne fait pas perdre le SMS demandé » est venu après le code et passait d'emblée.

## 5. Contrôles

Dans `fe042-node`, sur 494a511 (dernier commit de code et de test) :

```
npm run lint, npm run typecheck, npm run build : sans erreur
npm run api:generate : identique
JS initial 118,94 Ko gzip (117,13 avant), CSS 3,49 Ko ; HelpPage 1,86 Ko + 0,76 Ko, préchargé par le service worker
vitest run --coverage : 86 fichiers, 1725 passés ; lignes 99,29 %, branches 95,01 % ; features/help : 100 % des lignes
playwright test : 334 passés, 1 échec
```

- L'échec Playwright est le test de focus connu, `gestion-realisations.spec.ts:127` (à corriger par FE-049) ; répété 4 fois : 3 réussites, 1 échec.
- Passe Playwright précédente : 333 passés, 2 échecs de `login-code-taps` à 360 x 640 (alerte non apparue en 5 s, avant tout toucher répété). `login-code-taps` et `login-sms-taps` répétés 8 fois : 352 passés ; passe complète suivante sans cet échec.
- Passe Vitest précédente : 1 échec (`HomePage`, page `/cartes` différée pas chargée en 1 s) ; le dossier seul et la passe suivante sont verts.
- Un avertissement `act`/`Suspense` d'`AppShell.test.tsx` subsiste (antérieur).

## 6. Choix à confirmer

1. La consigne dit « ni par message **ni au téléphone** ». La procédure de BE-014-b fait donner le code par l'équipe, jamais demander.
2. « Personne » ne doit demander le code de connexion.
3. Un compte désactivé, un signalement, un téléphone perdu sans SMS : « adressez-vous à l'équipe », sans promesse de délai ni de résultat.
4. Le sujet WhatsApp se choisit dans une liste ; l'e-mail n'a ni objet ni texte prérempli.
5. WhatsApp exige un mobile (6) ; l'appel accepte un fixe (3).
6. Horaires affichés seulement s'il existe au moins un moyen de contact.
7. Le lien de connexion est un petit « Aide » en haut, moins visible qu'une phrase complète.
8. Sur un refus de création de vitrine, « Aide et contact » passe avant « Retour à l'accueil ».

## 7. Réponses à compléter après FE-049 (mise en ligne et QR)

| Ancre | À revoir |
|---|---|
| `vitrine-visible` | Comment mettre en ligne, ce qu'il faut (métier, quartier, photo de présentation) |
| `ajouter-des-photos` | Ne parle que des réalisations : ajouter la photo de présentation |
| (nouvelle) | Où trouver le QR code et le lien de sa vitrine, les imprimer, les renouveler |
| (nouvelle) | Partager sa vitrine |

Avec la recherche (FE-036), la fidélité (écrans réels) et un bouton de signalement : revoir `signaler-une-vitrine`, `cartes-de-fidelite`, `a-quoi-sert-une-carte`.

## 8. Limites

- Quitter la connexion pour l'aide perd le numéro saisi et l'étape. Au retour, il faut retaper le numéro : « Saisir le code du SMS » est alors proposé (testé), et « J'ai un code de l'équipe » reste disponible.
- Les limites citées dans les textes (30 réalisations, 5 Mo, JPEG/PNG/WebP, 10 vitrines, 7 jours) sont recopiées du code : les changer demande de changer `fr.json`.
- Dans la version de démonstration, l'aide dit les cartes « bientôt » alors que des exemples sont affichés.
- La lecture hors ligne suppose une première visite avec réseau.
- À police 200 %, la page est très longue et « e-mail » peut se couper sur son trait d'union.
- Fusion avec FE-049 : fichiers communs possibles, `features/shop/CannotCreate.tsx` et la fin de `fr.json` (section `help` ajoutée).

## 9. Non vérifié

- Aucun essai contre le vrai backend, sur un téléphone réel, avec un lecteur d'écran, Safari/iOS ou une application réellement installée.
- L'ouverture réelle de WhatsApp, du téléphone et de la messagerie (les liens seuls sont contrôlés).
- Les coordonnées affichées n'ont été vues qu'avec des valeurs factices, posées dans la copie du conteneur.
- Captures sous Chromium, vues en partie.
- Aucune relecture par un agent de revue de code ou de sécurité.

## 10. Réponse à la revue QA (`docs/qa/FE-042-front.md`)

| Point | Réponse |
|---|---|
| M1 sujet WhatsApp | « Voir les contacts » transmet le sujet de sa réponse (état de navigation, liste fermée), même après un autre choix. Vaut pour les 4 réponses citées, et pour « J'ai perdu mon téléphone » et « supprimer mon compte », qui ont maintenant ce lien |
| M2 retour à la connexion | « Revenir à la connexion » en haut de `/aide` et dans les réponses « Se connecter », pour qui vient de la connexion. Retour à l'étape quittée (numéro, code du SMS, code de l'équipe), page demandée avant la connexion gardée, retour du téléphone compris. Aucun SMS redemandé, blocages et attentes conservés |
| m1 | « Ne le dites et ne l'envoyez à personne » ; consigne du haut : « Ne donnez votre code de connexion à personne. L'équipe ne le demande jamais, ni par message ni au téléphone. » |
| m2 | « 5 minutes » : le code de l'équipe suit `OTP_TTL_SECONDS` = 300 (`backend/config/settings/base.py`) |
| m3 | Dit que les appareils peuvent tous s'appeler « Appareil sans nom » : garder « Cet appareil » et déconnecter tous les autres |
| Carte SIM perdue | « Téléphone perdu avec sa carte SIM ? Contactez l'équipe. » Ni procédure, ni délai, rien sur les rappels (BE-074) |
| m4 | La phrase « Le reste demande le réseau » est retirée ; communes et métiers déjà affichés ajoutés |
| m5 | « Présenter mon activité » nommé, lien vers `/vitrine/nouvelle` ; « Créer ma vitrine » pour un professionnel |
| m6 | Plus de « grisé », « HEIC », « JPEG, PNG ou WebP », « Mo » ; « réalisations » n'apparaît que dans le nom du bouton, expliqué |
| m7 | Le lien « Aide » mène à `#se-connecter`, `#code-non-recu`, `#trop-d-essais` ou `#compte-desactive` selon l'écran |
| m8 | Quatre tests ajoutés. Ils passent d'emblée ; mutations rejouées sur la copie du conteneur, les quatre font échouer `vitest run src/features/help` |
| m9 | Textes de la page dans `src/i18n/fr.help.json`, chargés avec elle ; `fr.json` ne garde que les trois libellés des points d'entrée |

**Ce qui est retenu pour le retour** (`features/auth/loginResume.ts`, dans `services`) : numéro, étape et page demandée, en mémoire seulement, notés au toucher de « Aide ». Effacés au retour sur la connexion, à la connexion, à la déconnexion et après **10 minutes** (le temps d'obtenir un code de l'équipe, qui en dure 5). Ni le code saisi, ni rien dans l'adresse ou le stockage du navigateur. Un rechargement de la page l'efface.

**Réponses selon l'étape :** « Je ne reçois pas le code » et « Trop d'essais » citent les boutons de l'écran quitté (`a`, `aSms`, `aTeam` dans `fr.help.json`). La suppression du « SMS conservé » de l'ancien test est remplacée par les tests de `LoginReturn.test.tsx`.

**Limites ajoutées ou changées**

- Les limites du §8 sur le numéro à retaper et sur « Mo », « HEIC » ne valent plus.
- L'avertissement d'une demande de SMS quittée sans réponse (étape du code de l'équipe) n'est pas rétabli au retour ; « Saisir le code du SMS » est proposé si la demande a abouti.
- « Comment me connecter ? » décrit le parcours depuis le début (« Recevoir le code »), quelle que soit l'étape quittée.
- Après « Revenir à la connexion », le retour du téléphone mène à un écran de connexion vierge.
- Si les 10 minutes passent pendant la lecture, le lien affiché mène à l'étape du numéro, vide.

**Échec initial (67b65d8) :** `vitest run src/features/help src/features/auth/loginResume.test.ts` : 24 échecs, 29 réussites, et `loginResume.test.ts` en échec faute de module.

**Contrôles sur b343e0f (dernier commit de code ou de test) :**

```
npm run lint, npm run typecheck, npm run build : sans erreur
npm run api:generate : identique
JS initial 117,39 Ko gzip (117,13 sur main, 118,94 avant la revue), CSS 3,49 Ko
vitest run --coverage : 88 fichiers, 1757 passés ; lignes 99,32 %, branches 95,16 %
playwright test : 336 passés
```

La première passe Playwright sur ce commit est invalide : 34 échecs dont des « Target crashed », pendant qu'une passe tournait aussi dans `fe049-node` (mémoire partagée). La passe ci-dessus est la suivante, sans changement de code ; `fe049-node` y a aussi travaillé une partie du temps. Le test de focus de `gestion-realisations` n'y a pas échoué. L'avertissement `act`/`Suspense` d'`AppShell.test.tsx` subsiste (antérieur).

**Non vérifié :** comme au §9. Le retour à la connexion n'a pas été essayé sur une application installée ni sur iOS.
