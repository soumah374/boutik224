# FE-043 : conditions d'utilisation et confidentialité (frontend)

Statut : PRÊT POUR QA, après le rejet du rapport `docs/qa/FE-043-front.md` (commit examiné 568138a). Branche `feat/FE-043-conditions-confidentialite`, dernier commit de code `c793203`, `origin/main` (FE-049, de550f6) fusionnée.

**Les deux textes sont des projets. Aucun n'est validé, rien n'est publié, aucun réglage `LEGAL_*` n'a été posé.** Le contrat d'API et le backend n'ont pas changé.

## Écrans et parcours

| Écran | Contenu |
|---|---|
| `/conditions`, `/confidentialite` | publics, bandeau « Projet, non validé », rappel en tête de chaque page imprimée, résumé en tête de chaque partie, sommaire, informations manquantes « à compléter », lisibles hors ligne |
| Liens | Profil, connexion (étape du numéro), aide, pied de page des pages publiques, formulaire de vitrine (nouvelle fenêtre) |
| `/accord` | textes en entier, case non cochée, « Accepter et continuer » ; « Sans accepter » : se déconnecter, supprimer le compte |
| « Mettez l'application à jour » | la version demandée ne peut pas être montrée : rien à accepter, « Continuer pour le moment » |
| « Les textes changent » | l'application est en avance sur le serveur : pas de mise à jour à proposer, « Continuer pour le moment » |
| Création de vitrine | version publiée : jamais de vitrine sans la preuve |

Tant que `legal.published` est faux et qu'aucune version d'information publique n'est publiée, rien n'est demandé. Seule différence : `GET /legal/` est lu à l'envoi du formulaire de création.

## Réponse à la revue QA

| Point | Réponse | Tests |
|---|---|---|
| B1 empreinte « 48 heures » | « trois jours au plus » ; backend non modifié | `texts.test.ts` |
| B2 demande jamais confirmée | « elle expire et cette empreinte est effacée » ; mon ancien constat n° 1 était faux, retiré | `texts.test.ts` |
| B3 « Projet » sur la 1re page seulement | en-tête répété par le navigateur à sa propre place. Vérifié sur des PDF réels (`page.pdf`, A4) : confidentialité 5 pages, conditions 2 pages, la mention sur chacune | `e2e/legal.spec.ts` |
| M1 durée de l'adresse IP | aucune durée pour l'IP ; journaux de l'hébergement « à compléter » (`serverLogRetention`) | `texts.test.ts`, `legal.test.ts` |
| M2 liste de ce qui reste | liste complète : appareils, vitrine et annonces vidées, passages, cartes, notes, paiements, signalements, contestations, notes de modération, visites, ambassadeur, preuves d'accord, sauvegardes, journal d'équipe, traces des codes, journal des SMS (empreinte, deux chiffres, durée `smsLogRetention`) | `texts.test.ts` |
| M3 signalement annoncé | « pas encore de bouton » et renvoi vers « Aide et contact » | `texts.test.ts` |
| M4 vitrine sans preuve | version lue à l'envoi ; lecture lente : message d'attente ; en échec ou hors ligne : rien n'est créé, saisie gardée ; version non montrable : mise à jour ou attente, rien n'est créé ; rien de publié : création comme avant | `publicProfileConsent.test.tsx` |
| M5 lien « Aller au contenu » imprimé | lien et barre du bas masqués ; aucun élément positionné visible à l'impression | `e2e/legal.spec.ts` |
| m1 CSS dans un commit `test` | historique non réécrit ; dans cette reprise, aucun code de l'application dans un commit `test` | - |
| m2 assertions affaiblies | « aucune lecture du profil » rétabli sur `/`, `/aide`, `/conditions` (`/vitrines` seule exceptée : elle lit le profil elle-même) ; rôle d'alerte rétabli | `ConsentPage.test.tsx` |
| m3 case après relecture | test ajouté ; il échoue sur le mutant de la revue | `ConsentPage.test.tsx` |
| m4 garde du double envoi | test ajouté ; il échoue sur le mutant | `ConsentPage.test.tsx` |
| m5 archive et registre retirés ensemble | `published` liste les versions publiées dans `config/legal.ts` ; chacune exige son archive | `archive.test.ts` |
| m6 publication | « Continuer pour le moment » : rien n'est accepté, tenu en mémoire, par compte et par textes | `ConsentPage.test.tsx`, `legal.spec.ts` |
| m7 codes et promesses | le code d'un passage se donne au commerçant ; promesses retirées (liste plus bas) | `texts.test.ts` |
| m8 « à tout moment » | compte suspendu : s'adresser à l'équipe | `texts.test.ts` |
| m9 omissions | SMS de solde sans compte, commerçant et ambassadeur destinataires, compte et vitrine gardés tant qu'on ne les supprime pas | `texts.test.ts` |
| m10 profil tardif | une page où la saisie a commencé reste ; la suivante demande | `ConsentPage.test.tsx` |
| `gestion-realisations.spec.ts:127` | défaut de l'application (restitution du focus à la fermeture du dialogue), déjà corrigé par FE-049 (`useFocusOnceClosed`, test ajouté par FE-049). 40 passages sur 40 | - |

Deux points de plus que la revue :
- `config/contact.ts` est **vide** : les textes renvoient vers « Aide et contact », qui n'offre aujourd'hui aucun moyen de joindre l'équipe. La validation d'un texte est désormais refusée tant qu'il est vide.
- La relecture a aussi corrigé « le commerçant voit des totaux par jour » (aucun écran ne les affiche).

## Fusion de FE-049

- Conflits : `fr.json`, `Shop.module.css`, les deux côtés gardés. `openapi/`, client généré et `backend/` identiques à `main`.
- Interaction corrigée : FE-049 oublie le numéro retenu dès qu'on quitte l'aide ou la connexion, donc aussi en allant lire un texte. `/conditions` et `/confidentialite` sont ajoutées aux pages qui le gardent.
- `lib/useDoubt` et `DoubtNotice` sont utilisés par la demande d'accord (doute posé sur le profil, gardé d'une page à l'autre) ; `useProfile` lève le doute à chaque lecture réussie. `mayHaveSucceeded` vient de `api/errors`.
- Textes relus pour la mise en ligne par le commerçant, le QR code et son renouvellement, les photos retirées.

## Tests : rouge observé

Chaque lot a été commité en `test` avant son `feat` ou `fix`.

- Textes : 14 échecs sur 41, puis 2 (FE-049), puis 3 (seconde relecture).
- Demande d'accord : 7 échecs sur 41.
- Preuve à la création de vitrine : 11 sur 11.
- Numéro retenu : 2 sur 9.
- Impression : 2 parcours sur 2.

Corrections de **mes tests** après l'implémentation : délai du titre « Avant de continuer » porté à 4 s (1 échec sur 5, premier chargement différé) ; réponse tardive attendue dans `act` ; bandeau visé par son rôle (le rappel d'impression répète le texte) ; test « redemandé » qui passe par une modification du profil au lieu d'attendre une relecture.

Comportements attendus **changés** par la revue, donc tests réécrits : « versions illisibles : la vitrine se crée » et « un projet n'est jamais envoyé » créaient la vitrine sans le champ ; ils exigent maintenant qu'elle ne soit pas créée.

Tests antérieurs à FE-043 modifiés : `AppShell.test.tsx`, `test/server.ts`, `e2e/login-blocked.spec.ts` (contrôle axe page entière), et dans cette reprise `e2e/devenir-pro.spec.ts`, `e2e/shop.spec.ts`, `e2e/vitrine-gestion-maquette.spec.ts` (`/legal/` simulé, lu désormais à l'envoi).

## Résultats sur `c793203`

- `npm run lint` (Prettier compris), `npm run typecheck`, `npm run build` : sans erreur.
- `npm run api:generate` : client identique (`cmp`).
- Vitest : 98 fichiers, 2 052 tests verts ; couverture 99,2 % des lignes, 94,76 % des branches.
- Playwright : 392 verts.
- Bundle initial : 121 Ko de JavaScript et 3,5 Ko de CSS en gzip (FE-049 comprise). `__LEGAL_PREVIEW__` absent de `dist/`.

## Affirmations et sources

Chemins sous `backend/apps/` sauf mention. `front/` = `frontend/src/`.

### Politique de confidentialité

| Phrase | Source |
|---|---|
| L'éditeur répond de vos données, et informations « à compléter » | `front/config/legal.ts` |
| Compte par mobile guinéen, code par SMS ou de l'équipe | `accounts/phone.py:33` ; `accounts/models.py:361` |
| Numéro chiffré et empreinte | `accounts/models.py:137-138` |
| Nom facultatif, langue, type, dates | `accounts/models.py:121-150` |
| Appareils : identifiant et dates | `accounts/models.py:258` |
| Choix marketing et date | `accounts/models.py:145` |
| Accords : texte, version, date | `accounts/models.py:412` |
| Code d'équipe : auteur, motif, empreinte, deux chiffres | `accounts/models.py:361-400` |
| Journal d'équipe : qui, quand, motif, jamais effacé | `core/models.py:180` |
| L'application masque les numéros dans ses journaux | `core/log_filters.py:442` |
| IP utilisée contre les abus, le plus souvent en empreinte | `core/throttling.py:43` (seule clé en clair, une minute) ; `accounts/verify_quota.py` ; `shops/audience.py:62` |
| Tout le contenu d'une vitrine en ligne est public | `shops/api/serializers.py:300-345` |
| C'est vous qui la mettez en ligne | `front/features/shop/Publication.tsx` |
| Position facultative | `shops/models.py:125` (non requise) |
| Photos réduites, sans métadonnées | `listings/imaging.py:137-146` |
| Original supprimé après traitement | `listings/services.py:219` et fin de `process_media` |
| Photo réduite visible par son adresse | `listings/storage.py` (préfixe `media/`), décision BE-021 |
| Photo inutilisée supprimée après 7 jours | `listings/cleanup_services.py:71-99` ; `config/settings/base.py:312` |
| Vues, « Appeler », « WhatsApp » ; totaux par jour | `shops/models.py:239` |
| Totaux pas encore affichés | aucun appel à ces totaux dans `front/` |
| Empreinte de compte ou IP et navigateur, trois jours au plus | `shops/audience.py:43, 62, 111` (échéance relancée dans la journée) |
| « Près de chez moi » sans envoi | `front/features/home/useNearMe.ts:59` |
| Passage : numéro saisi, code par SMS, champs notés | `trust/services.py:154` |
| Demande non confirmée : expire, empreinte effacée | `trust/models.py:145` ; `trust/services.py:60, 399` |
| SMS de solde avec ou sans compte, sans refus dans l'application | `loyalty/balance_services.py:77-115` ; `core/notifications/sms_quota.py:19` ; aucun écran de préférence |
| Fichier clients : nom, deux chiffres, dernier passage, solde | `loyalty/customer_selectors.py:15-60` |
| Avis publics sans nom | `trust/api/review_views.py:51-57` |
| Signalement ou contestation lus par la modération | `trust/models.py:284` ; `backoffice/models.py` |
| Position de l'ambassadeur | `ambassadors/models.py:130` |
| Aucun paiement à l'écran | aucun écran de paiement dans `front/` |
| Paiement : montant, opérateur, dates, état, reçu | `payments/models.py:110-170` |
| MTN reçoit le numéro | `payments/providers/mtn_momo.py:121` |
| Connexion et appareil gardés | `front/api/tokens.ts:6` |
| Thème, accueil vu, référentiels | `front/theme/theme.ts:10` ; `front/features/welcome/welcomeMemory.ts:5` ; clés `boutik224.ref.*` |
| 10 vitrines, 7 jours, sans photo ni position | `front/features/shop-public/shopCache.ts:10-20` |
| Repère de la demande de code, attente entre SMS | `front/features/auth/smsChallenge.ts:11` ; `smsGuard.ts:12` |
| Fichiers de l'application | `frontend/vite.config.ts` (précache) |
| Aucun outil de publicité ou d'audience tiers | `frontend/package.json` |
| Totaux et clients destinés au commerçant | lignes ci-dessus |
| L'ambassadeur : nom, état, quartier des vitrines de son code | `ambassadors/api/serializers.py:66-71` |
| L'équipe voit le numéro | `accounts/admin.py` (fiche du compte) |
| Fournisseur de SMS, hébergeur | `core/sms_providers.py` |
| Liens « Appeler », « WhatsApp », « Itinéraire » | `front/features/shop-public/publicShop.ts:143` |
| Traces 12 mois, historique 90 jours | `accounts/services.py:643` ; `core/notifications/tasks.py:79` ; `base.py:228, 408` |
| Numéro pour le solde : 25 h, chiffré | `trust/visit_phones.py:18` |
| Empreinte d'un passage confirmé sans compte : 30 jours | `trust/services.py:399-440` ; `base.py:381` |
| Empreinte portée par la carte ; carte inactive supprimée | `loyalty/models.py` (`Card.phone_hash`) ; `loyalty/reward_services.py:130-165` |
| Compte et vitrine gardés | aucune purge dans `accounts/` ni `shops/` |
| Journal des SMS, passages, paiements sans effacement | `core/models.py:107` ; aucune purge trouvée |
| Suppression : effacé | `accounts/services.py:857-920` ; `shops/services.py:656` ; `listings/listing_services.py:390, 436` ; `trust/services.py:463` ; `trust/review_services.py:140` ; `trust/report_services.py:205` |
| Compte suspendu : ne peut plus se connecter | `accounts/team_services.py:121` |
| Restent | mêmes fonctions ; `ambassadors/services.py:533` ; `accounts/models.py:412` ; `core/models.py:107, 180` |
| Copie lisible 7 jours hors ligne | `front/features/shop-public/shopCache.ts:11` |
| Nom modifiable, marketing, appareils, suppression | `front/features/profile/` |

### Conditions

| Phrase | Source |
|---|---|
| Éditeur, hébergeur, âge, droit | `front/config/legal.ts` |
| Vitrine consultable sans compte, lien ou QR | `shops/services.py:741, 757` ; `front/routes/AppRoutes.tsx` |
| Annonces, recherche, carte pas encore proposées | `front/routes/AppRoutes.tsx:61-62` |
| Un compte par numéro | `accounts/models.py:138` (unique) |
| Code de connexion personnel ; code de passage au commerçant | consigne ; `trust/services.py:321` |
| Créer fait un compte professionnel, sans validation | `shops/services.py:173` |
| Une seule vitrine | `shops/models.py:50` |
| Mise en ligne : métier, quartier, photo | `shops/models.py:125` |
| Numéros masqués dans la description | `shops/services.py:155` |
| QR renouvelable, lien inchangé | `shops/services.py:741` ; `front/features/shop-qr/QrPanel.tsx:47` |
| Pas de bouton de signalement | aucun appel de signalement dans `front/` |
| Suspension d'annonce, de vitrine, de compte | `listings/listing_services.py:417` ; `shops/services.py:278` ; `accounts/team_services.py:121` |
| Montants en GNF | `payments/models.py` |
| Suppression définitive | `accounts/services.py:857` |
| Accord redemandé quand un texte change (« peut ») | BE-075, `LEGAL_*_REQUIRED_VERSION` |

Les durées viennent des valeurs **par défaut** des réglages : à comparer avec la production avant publication.

## Engagements à faire confirmer par le responsable

Retirés ou adoucis, car rien dans le code ne les tient :

1. « L'équipe ne demande jamais votre code » (retiré).
2. « Les conditions d'un paiement seront ajoutées avant qu'il soit proposé » (retiré).
3. « Après un changement important, l'application vous demande votre accord » (devenu « peut »).
4. Les textes disent « adressez-vous à l'équipe » pour signaler un contenu et pour un compte suspendu : il faut des coordonnées dans `config/contact.ts` et quelqu'un pour répondre, y compris pour supprimer le compte d'une personne suspendue.

## À demander au responsable

Dans `frontend/src/config/legal.ts` (douze champs, vides) :

1. Éditeur, adresse, immatriculation.
2. Contact pour les données personnelles.
3. Hébergeur et pays d'hébergement.
4. Âge minimum.
5. Droit applicable.
6. Durée de conservation : preuves d'accord, sauvegardes, journal des SMS, journaux de l'hébergement (adresse IP).

Et dans `frontend/src/config/contact.ts` : au moins un moyen de joindre l'équipe.

## À faire vérifier par un juriste

Aucune loi n'est citée dans les textes.

- Loi applicable aux données personnelles et formalités auprès d'une autorité.
- Transfert hors de Guinée (hébergeur, SMS, photos).
- Base de chaque traitement ; droits d'accès, de copie, de rectification et d'opposition.
- SMS de solde sans moyen de refus, à des personnes sans compte.
- Mineurs et âge minimum.
- Responsabilité de l'éditeur, contenus interdits, suspension et recours.
- Conservation après suppression (preuves, passages, paiements, journaux).
- Conditions de paiement avant tout paiement.

## Conservation : proposition, à décider

| Donnée | Proposition | Raison | Autres choix |
|---|---|---|---|
| Preuves d'accord | vie du compte, puis le délai de contestation fixé par le juriste | prouver l'accord tant qu'il est contestable | sans limite (état actuel) ; effacement avec le compte |
| Sauvegardes | 30 jours glissants | panne découverte tard, sans garder longtemps les comptes supprimés | 7 jours ; 90 jours |
| Journal des SMS | 90 jours | aligné sur l'historique des messages ; litiges avec le fournisseur | 30 jours ; 12 mois comme les traces de codes |
| Journaux de l'hébergement | 30 jours | diagnostiquer un abus | 7 jours ; 12 mois |

Aucune purge n'existe pour les preuves et le journal des SMS : il faudra une tâche backend.

## Publier

1. Remplir `config/legal.ts` et `config/contact.ts`.
2. Faire relire les deux textes et l'information publique (`shop.present.*` dans `fr.json`).
3. Comparer les durées écrites avec les réglages de production.
4. Poser la date dans `version`, l'ajouter à `published`, passer `validated` à `true` (conditions et confidentialité ensemble).
5. `LEGAL_ARCHIVE=1 npx vitest run src/features/legal/archive.test.ts`, puis commiter `features/legal/archive/`.
6. Rejouer les tests, déployer le frontend.
7. Poser les `LEGAL_*` avec les mêmes versions sur l'API et les workers, puis redémarrer.

Entre les étapes 6 et 7, personne n'est bloqué pour son compte (« Continuer pour le moment »). En revanche, si l'application porte une version d'information publique différente de celle en ligne, **la création de vitrine est refusée** jusqu'à ce que les deux concordent : enchaîner 6 et 7.

## Choix à confirmer

- Pied de page sur les pages publiques seulement ; accord demandé sur les pages du compte ; une seule case.
- « Continuer pour le moment » est proposé dès que le texte ne peut pas être montré ; il vaut jusqu'à la fin de la session ou un changement des textes attendus.
- Si `/legal/` est illisible, la création de vitrine est bloquée, même quand rien n'est publié.
- « Mettre à jour » depuis la création de vitrine recharge la page et perd la saisie ; l'écran le dit.
- En développement et en démonstration seulement, `window.__LEGAL_PREVIEW__` tient les textes pour validés.

## Observations sur le backend (non modifié)

1. `shops/audience.py:111` relance l'échéance à chaque visiteur du jour : le commentaire du module annonce 48 h, c'est jusqu'à trois jours.
2. `accounts/verify_quota.py:36` : l'index des échecs contient des empreintes d'IP et son échéance est relancée à chaque échec ; sous des échecs continus, aucune durée n'est bornée. C'est pourquoi le texte n'en donne pas.
3. `SmsLog` n'a aucune purge.
4. La durée des sauvegardes n'est définie nulle part.

## Limites

- Aucun essai contre le vrai backend ni sur un appareil réel ; aucune écoute avec un lecteur d'écran.
- Les textes ont été confrontés au code par lecture ; `texts.test.ts` ne fige que les phrases qui avaient été fausses.
- Impression vérifiée avec Chromium seulement. La répétition d'un en-tête de tableau n'est pas garantie par Safari.
- Le message de blocage de la création de vitrine n'a pas de capture : il est couvert par les tests de composant seulement.
- Les PDF ont été regardés ; le test automatique vérifie la structure et le nombre de pages, pas le texte de chaque page.
- Contrairement à la consigne, une suite Vitest complète et 40 passages d'un test Playwright ont tourné pendant que `be014a-run` exécutait `pytest` (vérification enchaînée à la commande au lieu d'être lue avant).
- Pas de revue par un agent relecteur (aucun outil d'agent dans cette session).
- Textes en français seulement.
