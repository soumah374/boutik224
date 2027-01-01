# FE-043 : conditions d'utilisation et confidentialité (frontend)

Statut : PRÊT POUR QA. Branche `feat/FE-043-conditions-confidentialite`, dernier commit de code `74a1e3b`.

**Les deux textes sont des projets. Aucun n'est validé, rien n'est publié, aucun réglage `LEGAL_*` n'a été posé.** Le contrat d'API n'a pas changé.

## Écrans et parcours

| Écran | Contenu |
|---|---|
| `/conditions`, `/confidentialite` | publics, bandeau « Projet, non validé » (aussi à l'impression), résumé en tête de chaque partie, sommaire, informations manquantes « à compléter », lisibles hors ligne |
| Liens | Profil (en ligne et hors ligne), connexion (étape du numéro seulement), aide, pied de page des pages publiques, formulaire de vitrine (nouvelle fenêtre) |
| `/accord` | textes en entier, une case non cochée, « Accepter et continuer » ; sous « Sans accepter » : se déconnecter, supprimer le compte ; retour à la page voulue |
| « Mettez l'application à jour » | la version demandée n'est pas dans l'application : rien n'est proposé à l'accord |
| Création de vitrine | `public_profile_consent_version` envoyé seulement si la version en ligne est celle affichée et validée |

Tant que `legal.published` est faux, rien n'est demandé.

## Critères et tests

| Critère | Tests (`frontend/`) |
|---|---|
| 1. Pages publiques, liens, hors ligne | `features/legal/LegalPage.test.tsx`, `legalLinks.test.tsx`, `e2e/legal.spec.ts` |
| 2. Bandeau « Projet » | `LegalPage.test.tsx`, `legal.spec.ts` (impression) |
| 3. Textes simples, résumés | `LegalPage.test.tsx` ; sources ci-dessous (relecture humaine) |
| 4. Fichier unique, « à compléter », validation refusée | `config/legal.test.ts` |
| 5. Version et archive | `features/legal/archive.test.ts` |
| 6. Demande d'accord, erreurs, réponse perdue | `ConsentPage.test.tsx`, `updateApp.test.ts`, `legal.spec.ts` |
| 7. Lire, sortir, supprimer sans accepter ; case non cochée ; retour | `ConsentPage.test.tsx` |
| 8. Accord de la vitrine | `publicProfileConsent.test.tsx` |
| 9. 360 / 1280, thèmes, clavier, 200 %, chargement différé | `legal.spec.ts` |

## Rouge observé

- Lot 1 (`bd939f8`) : 4 fichiers en échec. `legal.test.ts`, `LegalPage.test.tsx` et `archive.test.ts` sur des modules absents (`config/legal`, `legalFormat`) ; `legalLinks` 7 échecs, 1 réussite (la garde « aucun lien à l'étape du code », déjà vraie).
- Lot 2 (`b18847c`) : 3 fichiers en échec. `ConsentPage.test` et `updateApp.test` : `Failed to resolve import "./updateApp"` ; `publicProfileConsent` : 8 sur 8.
- Date (`894d8b6`) : 2 échecs sur « Version du 1er janvier 2027 ».
- Journal de l'équipe (`50f3ee0`) : 1 échec.

Des tests ont été corrigés **après** l'implémentation, parce qu'ils étaient faux et non le code : simulations de référentiels manquantes, clic « Se connecter » oublié, variable lue avant son affectation, formulation de message, assertion sur une lecture du profil que `/vitrines` fait déjà, assertion de type.

## Tests existants modifiés

- `components/layout/AppShell.test.tsx` : en production, le pied de page existe désormais sur les pages publiques et contient les deux liens.
- `test/server.ts` : le profil d'exemple porte `legal` (BE-075 § 7) ; `GET /api/v1/legal/` simulé « rien de publié ».
- `e2e/login-blocked.spec.ts` : le contrôle axe se fait page entière. À 740 px de haut, la navigation fixe recouvrait les liens tombés au ras de l'écran et axe les comptait comme cibles trop petites (ils font 48 px). Aucun contrôle retiré.

## Résultats sur `74a1e3b`

- `npm run lint` (Prettier compris), `npm run typecheck`, `npm run build` : sans erreur.
- `npm run api:generate` : client identique (comparé avec `cmp`, le conteneur n'a pas git).
- Vitest : 95 fichiers, 1 869 tests verts ; couverture globale 99,22 % (lignes), 95,03 % (branches). Les fichiers ajoutés sont au-dessus de 80 % en lignes.
- Playwright : 365 verts. Au premier passage complet de la tâche, `gestion-realisations.spec.ts:127` (instabilité connue, voir FE-044) avait échoué une fois.
- Bundle initial : 118 Ko de JavaScript et 3,5 Ko de CSS en gzip. Textes et écrans légaux en chargement différé, précachés. `__LEGAL_PREVIEW__` absent de `dist/`.
- Captures regardées à 360 px clair et sombre, à 200 % et à l'impression (échantillon). À 200 %, « Mes cartes » passe sur deux lignes dans la navigation et l'en-tête aussi : comportement existant.

## Affirmations et sources

Chemins sous `backend/apps/` sauf mention. « C » : politique de confidentialité, « U » : conditions.

| Affirmation | Source |
|---|---|
| Compte par mobile guinéen, code par SMS ou donné par l'équipe (C, U) | `accounts/services.py`, `AdminOtpIssue` |
| Numéro chiffré, empreinte (C) | `accounts/models.py` (`User.phone`, `phone_hash`), `core/crypto.py` |
| Nom facultatif, langue, type, dates, choix marketing (C) | `accounts/models.py` (`User`) |
| Appareils : identifiant aléatoire et dates (C) | `accounts/models.py` (`Device`), `frontend/src/api` |
| Accords gardés : texte, version, date (C) | `accounts/models.py` (`LegalAcceptance`) |
| Code d'équipe : auteur, motif, deux derniers chiffres (C) | `accounts/models.py` (`AdminOtpIssue`) |
| Journal des actions de l'équipe, jamais effacé (C) | `core/models.py` (`AuditEntry`), `core/journal.py` |
| Numéros masqués dans les journaux (C) | `core/log_filters.py` (`RedactionFilter`) |
| Adresse IP deux jours au plus (C) | `core/rate_limit.py`, `core/throttling.py`, `shops/audience.py` (`KEEP_SECONDS`) |
| Vitrine publique, position facultative (C, U) | `shops/api/serializers.py`, `shops/models.py` |
| Photos réencodées sans métadonnées, original supprimé (C) | `listings/imaging.py`, `listings/services.py` (`_delete_original_quietly`) |
| Miniatures accessibles par adresse (C) | `listings/storage.py` (préfixe `media/`), décision BE-021 |
| Photo inutilisée supprimée après 7 jours (C) | `MEDIA_UNUSED_RETENTION_DAYS` (`config/settings/base.py`) |
| Vues et appuis comptés, totaux par jour, empreinte 48 h (C) | `shops/audience.py` |
| « Près de chez moi » sans envoi de la position (C) | `frontend/src/features/home/useNearMe.ts` |
| Passage : saisie du numéro, code SMS (C) | `trust/services.py`, `trust/models.py` (`Transaction`) |
| Le commerçant voit nom, deux chiffres, dernier passage, solde (C) | `loyalty/customer_selectors.py` |
| Avis sans nom ; signalements lus par la modération (C) | `trust/` |
| Position de l'ambassadeur (C) | `ambassadors/services.py` |
| Aucun paiement dans l'application (C, U) | aucun écran de paiement dans `frontend/src` |
| Paiement de mise en avant, numéro transmis à MTN (C) | `payments/models.py`, `payments/providers/mtn_momo.py` |
| Stockage sur le téléphone (C) | `frontend/src` : clés `boutik224.*`, `features/shop-public/shopCache.ts` |
| Aucun outil de publicité ni de mesure d'audience tiers (C) | `frontend/package.json` |
| L'équipe voit le numéro (C) | fiche du compte dans l'administration Django (`accounts/admin.py`) |
| 12 mois, 90 jours, 25 h, 30 jours (C) | `ADMIN_OTP_TRACE_RETENTION_MONTHS`, `NOTIFICATION_RETENTION_DAYS`, `trust/visit_phones.py`, `TRANSACTION_PHONE_HASH_RETENTION_DAYS` |
| Aucun effacement automatique : journal SMS, passages, paiements (C) | aucune purge trouvée (`core/models.py` `SmsLog`) |
| Suppression : ce qui est effacé et gardé (C, U) | `accounts/services.py` (`anonymize_account`), `shops/services.py` (`_erase`), `trust/services.py` (`erase_client_data`) |
| Copie de vitrine lisible 7 jours (C) | `shopCache.ts` |
| Devenir pro sans validation, une vitrine par compte (U) | `shops/services.py` (`create_shop`), `shops/models.py` (`owner`) |
| Numéros masqués dans la description (U) | `shops/services.py` (`_clean_description`) |
| Motifs de signalement (U) | `trust/models.py` (`Reason`) |
| Suspension d'annonce, de vitrine, de compte (U) | `listings/listing_services.py`, `shops/services.py` (`suspend_shop`), `accounts/team_services.py` (`suspend_account`) |

Les durées viennent des valeurs **par défaut** des réglages : à comparer avec la production avant publication.

## À demander au responsable

Tout va dans `frontend/src/config/legal.ts` (vide aujourd'hui) :

1. Nom de l'éditeur, adresse, immatriculation.
2. Contact pour les données personnelles.
3. Hébergeur et pays d'hébergement.
4. Âge minimum (écrit en toutes lettres, par exemple « 18 ans »).
5. Droit applicable.
6. Durée de conservation des preuves d'accord et des sauvegardes.

## À faire vérifier par un juriste

Aucune loi n'est citée dans les textes.

- Loi applicable aux données personnelles et formalités auprès d'une autorité.
- Transfert hors de Guinée selon l'hébergeur, le fournisseur de SMS et le stockage des photos.
- Base qui justifie chaque traitement ; droits d'accès, de copie, de rectification et d'opposition (la politique ne promet que le contact).
- Mineurs et âge minimum.
- Responsabilité de l'éditeur, contenus interdits, procédure et recours en cas de suspension.
- Conservation après suppression du compte (preuves d'accord, passages, paiements, journaux).
- Journaux du serveur frontal (adresses IP), non décrits faute de configuration de production dans le dépôt.
- Conditions de paiement, à ajouter avant tout paiement dans l'application.

## Conservation : proposition, à décider

| Donnée | Proposition | Raison | Autres choix |
|---|---|---|---|
| Preuves d'accord | vie du compte, puis une durée fixée par le juriste (son délai de contestation) | prouver l'accord tant qu'il peut être contesté, pas au-delà | sans limite (état actuel) ; effacement avec le compte (plus de preuve) |
| Sauvegardes | fenêtre glissante de 30 jours | couvre une panne découverte tard ; un compte supprimé disparaît vite des copies | 7 jours (moins de recul) ; 90 jours (données effacées gardées plus longtemps) |

Aucune purge de ces données n'existe : la décision demandera une tâche backend.

## Publier

1. Remplir `config/legal.ts` et décider les durées.
2. Faire relire les deux textes et celui de l'information publique (`shop.present.*` dans `fr.json`).
3. Comparer les durées écrites avec les réglages de production.
4. Poser la date dans `version`, passer `validated` à `true` (conditions et confidentialité ensemble).
5. `LEGAL_ARCHIVE=1 npx vitest run src/features/legal/archive.test.ts`, puis commiter `features/legal/archive/`.
6. Rejouer les tests, déployer le frontend.
7. Poser les `LEGAL_*` avec les mêmes versions sur l'API et les workers, puis redémarrer. Correction mineure : changer `*_VERSION` seule. Changement important : `*_VERSION` et `*_REQUIRED_VERSION`.

Une application restée ancienne affiche « Mettez l'application à jour » : déployer le frontend avant les réglages.

## Choix à confirmer

- Pied de page sur les pages publiques seulement (`/`, `/bienvenue`, `/recherche`, `/cartes`, `/vitrines`, vitrine, annonce).
- Accord demandé à l'ouverture d'une page du compte, jamais sur les pages publiques ; une page déjà ouverte n'est pas interrompue.
- Une seule case pour les deux textes.
- Un texte encore en projet n'est jamais proposé à l'accord, même si le serveur publie sa version.
- La validation de tout texte, information publique comprise, exige toutes les informations.
- Version de l'information publique différente ou illisible : la vitrine est créée sans le champ, donc sans preuve.
- Liens placés avant la case, pour que « Créer ma vitrine » la suive au clavier.
- En développement et en démonstration seulement, `window.__LEGAL_PREVIEW__` tient les textes pour validés, pour tester `/accord`.

## Écarts et observations sur le backend (non modifié)

À examiner, sans demande bloquante :

1. Les passages **expirés** (jamais confirmés) gardent `client_phone_hash` sans limite : `_SETTLED` les exclut de l'effacement à 30 jours (`trust/services.py`). La politique le dit tel quel.
2. `SmsLog` n'a aucune purge.
3. La durée des sauvegardes n'est définie nulle part dans le dépôt.

## Raccord avec FE-049

- `useAcceptance.ts` traite lui-même la réponse perdue. Après la fusion de FE-049, il pourra passer par `lib/useDoubt` et `DoubtNotice` (commentaire en place).
- Conflits possibles : `fr.json` (bloc `legal`), `HelpPage.tsx`, `LoginPage.tsx`, `ShopCreatePage.tsx`, `ShopForm.tsx`, `AppRoutes.tsx`.
- Après fusion, relire U et C au regard de la mise en ligne des vitrines.

## Limites

- Aucun essai contre le vrai backend ni sur un appareil réel ; aucune écoute avec un lecteur d'écran (axe, rôles et clavier seulement).
- La fidélité exacte des textes au code a été vérifiée par lecture, sans test automatique.
- Les spécifications Playwright existantes ne simulent pas `GET /api/v1/legal/` : le serveur de prévisualisation écrit une erreur de proxy, sans effet sur les tests.
- Pas de revue par un agent relecteur (aucun outil d'agent dans cette session).
- Textes en français seulement.
