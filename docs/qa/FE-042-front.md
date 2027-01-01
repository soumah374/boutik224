# Rapport QA FE-042 – front

**Date :** 2027-01-01
**Commit examiné :** 5f62d2b (contre-vérification, section 7) ; première revue sur 7585c36 (base 191a8e1)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 2

Les sections 1 à 6 sont la première revue (0 BLOQUANT, 2 MAJEUR, 9 MINEUR), gardée telle quelle.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Page, contact, format, points d'entrée | 0b0d989 | 494a511 | oui |
| Lien d'aide en haut de la connexion, accueil à deux liens | 0292de5 | 494a511 | oui |

Preuve d'échec initiale présente et cohérente : oui (42 échecs Vitest, 11 Playwright annoncés). Elle repose sur des bouchons non commités : je ne l'ai pas rejouée. Un test (SMS conservé après l'aide) est venu après le code, la passation le dit.

Tests existants : seul `HomePage.test.tsx` change (deux liens au lieu d'un), non affaibli. Entre 0b0d989 et 0292de5, le motif `imprimer|affiche` devient `imprim` (le mot « affiche » est légitime) et le contrôle axe se fait sur une fenêtre haute ; le recouvrement par la navigation reste contrôlé par `hiddenByNav`.

Mutations manuelles (copie `/opt/mut` du conteneur) : 12 essayées, 8 tuées, 4 survivantes (point m8).

## 2. Résultats automatiques

Conteneur `fe042-node`, copie `/opt/repo` comparée au commit jugé (aucun écart dans `frontend/`).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage` | 86 fichiers, 1725 passés ; lignes 99,3 %, branches 95 % ; `features/help` 100 % des lignes, 93,75 % des branches |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Client généré | `npm run api:generate` | identique |
| Sécurité (audits) | `npm audit` | non lancé (appel externe) ; aucune dépendance ajoutée |
| Migrations / schemathesis | sans objet | aucun changement d'API |
| Bundle | `npm run build` | JS initial 118,94 Ko gzip, contre 117,13 sur 191a8e1 reconstruit (+1,81) ; CSS 3,49 ; `HelpPage` 1,86 + 0,78 Ko, dans le service worker |
| Lighthouse | non lancé | |
| Playwright | `playwright test` | 335 passés, 0 échec (le test de focus instable est passé cette fois) |

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| 1. Page publique, sans appel, hors ligne, points d'entrée | `HelpPage.test.tsx` « sans appel d'API », « y aller » ; `help.spec.ts` « hors ligne », « depuis la connexion » | oui (lien du profil hors ligne non testé) |
| 2. Questions, clavier, lien direct | « la page » ; `help.spec.ts` « au clavier », « un lien direct » | oui |
| 3. Contact configurable, format | « contact » ; `contact.test.ts` | oui |
| 4. WhatsApp sans donnée personnelle | « message WhatsApp » | oui (sujet : voir M1) |
| 5. Consigne sur le code | « ce qui est dit » | oui (m1) |
| 6. Signalement, suppression | « ce qui est dit » | oui |
| 7. Mise en page, accessibilité, bundle | axe ; `help.spec.ts` 360/1280/200 %/thèmes | oui |

### Vérité des 20 réponses

Contrôlées contre le code, le contrat et les passations. Aucune réponse fausse ni fonction absente promise.

| Réponse | Constat |
|---|---|
| comment-me-connecter | exact (6 chiffres, compte créé à la première connexion). Suppose un fournisseur SMS en production (BE-014-b permet d'en être privé) |
| code-non-recu | exact ; voir M2 et m2 |
| trop-d-essais | exact : un code d'équipe remet à zéro les échecs du numéro (`verify_quota.reset_number`), un SMS non |
| compte-desactive | exact |
| code-secret | exact ; formulation : m1 |
| creer-ma-vitrine | exact ; m5 |
| vitrine-visible | exact (à compléter par FE-049) |
| modifier-ma-vitrine | exact (bouton « Modifier », absent si fermée) |
| numero-affiche | exact |
| signaler-une-vitrine | exact : l'API a `/api/v1/reports/` (cible vitrine), l'application n'a pas de bouton |
| ajouter-des-photos | exact (30, légende masquée, professionnel) |
| photo-refusee | exact (`validateImage` contrôle les 5 Mo avant la réduction ; HEIC refusé) |
| ranger-mes-photos | exact |
| cartes-de-fidelite, a-quoi-sert-une-carte | exacts pour la production (`ComingCards`) |
| modifier-mon-nom, messages-de-publicite | exacts |
| mes-appareils | exact, mais difficile à suivre : m3 |
| supprimer-mon-compte | exact (`anonymize_account` : nom, numéro, appareils, vitrine, annonces, cartes) |
| sans-reseau | 10 vitrines et 7 jours exacts ; dernière phrase trop forte : m4 |

### Autres contrôles (sondes navigateur)

- `/aide` avec un jeton de rafraîchissement enregistré et une API qui répondrait « compte désactivé », puis rechargement : **aucun appel `/api/`**.
- Connexion, SMS demandé, aide, retour (bouton retour ou icône Profil) : **1 seul SMS**, « Saisir le code du SMS » proposé, attente avant renvoi conservée. Même chose avec une demande encore sans réponse au départ (bouton désactivé, pas de second envoi).
- Coordonnées factices : `https://wa.me/224600000000?text=…` (texte fixe et sujet), `tel:+224300000000`, `mailto:aide@exemple.invalid` ; `rel="noopener noreferrer"` sur WhatsApp ; axe sans violation ; aucune cible sous 48 px.
- Coordonnées vides (livrées) : « Les contacts de l'équipe arrivent bientôt », aucun bouton ni horaire, aucune valeur inventée.
- Lien « Aide » à 360 px : 59 x 48 px, en haut à droite des étapes, souligné, visible sans défiler. À 200 %, il passe sous les étapes.
- Captures regardées : 360 et 1280 px, clair et sombre, 200 %. Rien ne déborde ; à 200 % « e-mail » se coupe au trait d'union.

## 4. Problèmes

### [MAJEUR] M1. Le sujet WhatsApp reste « Autre question » quand on vient d'une réponse
- **Où :** `frontend/src/features/help/Contact.tsx:33-36` ; `HelpPage.tsx:14` (le lien « Voir les contacts » mène à `#contact`) ; test `HelpPage.test.tsx:248`.
- **Observé :** le sujet ne suit que l'ancre de l'adresse. Ouvrir une question à la main ne la change pas. Sur `/aide`, ouvrir « Je ne reçois pas le code » (ou « Trop d'essais », « Ce compte est désactivé », « Signaler une vitrine ») puis toucher « Voir les contacts » : le sujet vaut « Autre question » dans les quatre cas.
- **Attendu :** le sujet de la réponse ouverte, comme l'annoncent la passation (§6.4) et le nom du test, qui ne couvre que l'arrivée par lien direct.
- **Reproduire :** les quatre parcours ci-dessus, puis lire la liste « Votre sujet ».

### [MAJEUR] M2. Aller lire l'aide pendant la saisie du code : le retour n'est pas guidé
- **Où :** `frontend/src/features/auth/LoginPage.tsx:50-57` ; `features/help/HelpPage.tsx` (aucun lien de retour) ; `fr.json:679`.
- **Observé :** depuis la saisie du code, « Aide » ouvre la réponse qui dit « touchez Renvoyer le code ». `/aide` n'a aucun lien vers la connexion (0 lien `/connexion`) : il faut le retour du téléphone ou l'icône Profil. On revient à l'étape du numéro, champ vide, avec « Saisir le code du SMS » et « Recevoir un nouveau code » ; « Renvoyer le code » n'y est pas. Aucun SMS n'est perdu ni renvoyé.
- **Attendu :** un retour visible vers la connexion, à l'étape quittée, ou une réponse qui dit quoi toucher au retour.
- **Reproduire :** `/connexion`, saisir un numéro, « Recevoir le code », « Aide », puis retour.
- **Limite :** non essayé sur une application installée (iOS sans bouton retour).

### [MINEUR]
- **m1** `fr.json:698` : « Vous ne le renvoyez à personne » se confond avec le bouton « Renvoyer le code ». Préférer « Ne le dites et ne l'envoyez à personne ». La consigne du haut (`fr.json:652`) ne parle que de l'équipe : un escroc qui se présente autrement n'est couvert que par une réponse repliée. Ajouter « Ne le donnez à personne ».
- **m2** `fr.json:680` et `trop-d-essais` : la durée du code de l'équipe (5 minutes, BE-014-b §6) n'est pas dite.
- **m3** `fr.json:770` : le front n'envoie pas de `device_name` (`authApi.ts:71-77`), tous les appareils s'affichent « Appareil sans nom ». « Déconnectez le téléphone perdu » ne dit pas lequel ; conseiller de déconnecter tous ceux qui ne sont pas « Cet appareil » et de faire bloquer la carte SIM (à valider).
- **m4** `fr.json:791` : « Le reste demande le réseau » alors que les communes et métiers enregistrés de l'accueil restent lisibles.
- **m5** `fr.json:704` : le bouton « Présenter mon activité », que voit un client, n'est pas nommé ; le lien « Ouvrir ma vitrine » s'adresse à quelqu'un qui n'en a pas encore.
- **m6** Vocabulaire : « grisé », « réalisations », « HEIC », « JPEG, PNG ou WebP », « Mo ». Réponses courtes par ailleurs.
- **m7** `LoginPage.tsx:52` : le lien mène à « Je ne reçois pas le code » même quand l'écran dit « Trop d'essais » ou « compte désactivé ».
- **m8** Mutations survivantes : retrait du rappel « N'écrivez jamais votre code » (`Contact.tsx:111`), sujet non mis à jour à une nouvelle ancre (`Contact.tsx:36`), retour arrière qui remonte en haut (`useAnchor.ts:17`), lien d'aide retiré du profil hors ligne (`ProfilePage.tsx:49`).
- **m9** Les textes `help.*` sont dans le bundle initial (+1,81 Ko gzip au total) alors que la page est différée. Acceptable (118,94 sur 200), à surveiller.

## 5. Tâches de suivi proposées
- M1 : « Voir les contacts » transmet le sujet de la question ; le tester.
- M2 : lien « Retour à la connexion » sur `/aide`.
- m1 à m5 : retouches de texte, avec la mise à jour prévue après FE-049.
- Avant la mise en service : remplir `config/contact.ts`. Tant qu'il est vide, « Adressez-vous à l'équipe » et « Voir les contacts » n'aboutissent à aucun moyen de la joindre.
- Hors tâche : `api/errors.ts:96` dit « Contactez le support » quand le reste dit « l'équipe ».

## 6. Contrôles non faits
Vrai backend, téléphone réel, application installée, iOS/Safari, lecteur d'écran, ouverture réelle de WhatsApp, du téléphone et de la messagerie, Lighthouse, `npm audit`, Stryker.

Réserve de méthode : au lancement de ma passe Playwright complète, un processus de test tournait peut-être dans `fe049-node` et je n'ai pas attendu. La passe est verte (335 sur 335) ; elle a pu en revanche charger la passe de l'autre tâche.

## 7. Contre-vérification du 2027-01-01 (commit 5f62d2b)

Corrections : 67b65d8 et 1608762 (tests), af05014 (correctif), b343e0f (test). La fusion de main par-dessus (4cb57d4) ne touche ni `frontend/` ni `openapi/`.

### Contrôles

Conteneur `fe042-node`, copie `/opt/repo` resynchronisée et comparée : aucun écart.

| Vérification | Résultat |
|--------------|----------|
| `npm run lint`, `typecheck`, `build` | sans erreur |
| Vitest, dossiers `help`, `auth`, `profile`, `shop`, `home`, `config`, `app`, `i18n`, `api`, `layout` | 49 fichiers, 980 passés, aucun avertissement `act` |
| Playwright : `help login devenir-pro home account connexion-profil session page-loading theme welcome` | 173 passés ; `fe049-node` au repos avant et après |
| Bundle initial | 117,39 Ko gzip (117,13 sur la base, 118,94 à la première revue) ; `HelpPage` 4,70 + 0,76 Ko |
| Suites complètes et couverture | non relancées (CI de la PR) ; les 1757 et 336 de la passation ne sont pas vérifiés |

Ordre test puis correctif respecté. Aucun test affaibli : le test « aller lire l'aide ne fait pas perdre le SMS » est remplacé par `LoginReturn.test.tsx`, plus strict ; le contrôle axe prend la hauteur réelle de la page.

Mutations (copie `/opt/mut`) : 13 essayées, 10 tuées, dont les 4 survivantes de la première revue. Survivantes : minuteur de `loginResume` retiré (sans effet observable, l'échéance est relue), et les deux du point n1.

### État des points

| Point | État | Constat |
|---|---|---|
| M1 sujet WhatsApp | corrigé | `state: { topic }` sur « Voir les contacts », liste fermée ; mutation tuée (5 tests) |
| M2 retour à la connexion | corrigé | voir ci-dessous |
| m1 | corrigé | « Ne donnez votre code de connexion à personne » ; « Ne le dites et ne l'envoyez à personne » |
| m2 | corrigé | « 5 minutes » exact (`OTP_TTL_SECONDS` = 300, code de l'équipe compris) |
| m3 | corrigé | « Gardez « Cet appareil » et déconnectez tous les autres » ; carte SIM : contact sans promesse |
| m4 | corrigé | communes et métiers ajoutés, phrase trop forte retirée |
| m5 | corrigé | « Présenter mon activité » nommé et lié ; « Créer ma vitrine » pour un professionnel |
| m6 | corrigé | plus de « grisé », « HEIC », « Mo » ; « réalisations » expliqué |
| m7 | corrigé | quatre ancres selon l'écran |
| m8 | corrigé | les quatre mutations échouent |
| m9 | corrigé | textes dans `fr.help.json`, absents du bundle initial |

Textes : les 20 réponses et leurs variantes `aSms` et `aTeam` relues. Aucune fausse ; les boutons cités existent sur l'écran retrouvé.

### M2 : sondes navigateur sur le build

| Essai | Résultat |
|---|---|
| Numéro dans l'adresse, l'état d'historique, `localStorage`, `sessionStorage`, cookies, console, adresses des requêtes | absent |
| Second onglet ouvert sur `/connexion` | champ vide |
| Retour depuis la saisie du code | étape retrouvée, 1 seul SMS, attente avant renvoi conservée |
| 11 minutes, minuteurs actifs puis horloge sautée (veille) | champ vide |
| Code SMS échu pendant la lecture (6 min) | étape retrouvée, « Renvoyer le code » actif ; après essai : « Ce code a expiré » ; aucun SMS parti tout seul |
| Connexion dans un autre onglet puis déconnexion | lien de retour disparu, champ vide |
| Blocage 429 | conservé au retour (test `LoginReturn`) |
| `/aide` hors ligne sans l'avoir ouverte | textes lisibles, aucune clé brute |
| 200 % à 360 px | aucun débordement |

### Points restants

#### [MINEUR] n1. Deux effacements non testés
- **Où :** `features/auth/LoginPage.tsx:29` (`loginResume.clear()` au retour) et `:111` (saisie vidée par « Changer de numéro »).
- **Observé :** retirer l'une ou l'autre ligne laisse les tests verts. La première porte la règle « effacé au retour sur la connexion ».
- **Attendu :** un test qui échoue.
- **Reproduire :** mutation, puis `vitest run src/features/help src/features/auth/loginResume.test.ts`.

#### [MINEUR] n2. Téléphone partagé : le numéro revient pendant 10 minutes
- **Où :** `features/auth/loginResume.ts`.
- **Observé :** saisie du code, « Aide », « Accueil », puis icône Profil : l'écran du code réapparaît avec le numéro en entier. Avant la correction, quitter la connexion l'oubliait.
- **Attendu :** conforme à la règle demandée (10 minutes) ; à confirmer par le responsable produit, ou effacer dès qu'on quitte `/aide` vers autre chose que la connexion.

Remarque sans point : après « Revenir à la connexion », le retour du téléphone garde l'étape à l'écran, et non un écran vierge comme l'écrit la passation (§10). Sans conséquence.

### Contrôles non faits
Comme au §6. Le retour à la connexion n'a pas été essayé sur une application installée ni sur iOS.
