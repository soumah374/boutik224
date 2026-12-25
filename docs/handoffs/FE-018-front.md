# Handoff FE-018 – « Vitrines » et « Ma vitrine » dans le langage de la maquette

**Branche :** feat/FE-018-design-vitrines (depuis `origin/main` 16c2ece)
**Statut :** PRÊT POUR QA

## 1. Écrans

| Route | Présentation | États |
|---|---|---|
| `/vitrines` | carte au motif ; « Vous avez déjà une vitrine ? » pour un visiteur | rôle en cours de lecture, rôle inconnu, hors ligne |
| `/vitrine` | nom et statut, actions, « Informations » et « Horaires d'ouverture » en cartes (deux colonnes dès 900 px) | chargement, erreur, 403, sans vitrine, non professionnel, fermée, hors ligne |
| `/vitrine/nouvelle`, `/vitrine/modifier` | quatre rubriques : activité, lieu, horaires, contact | chargement, erreurs sous les champs, message général, envoi en cours |

| Route | Pour qui, d'où | Action principale | Données de l'API |
|---|---|---|---|
| `/vitrines` | visiteur ou client, depuis la navigation | Se connecter (visiteur) ; Ma vitrine (rôle inconnu) ; aucune pour un client | `role` |
| `/vitrine` | professionnel, depuis la navigation ou le profil | Modifier ma vitrine, ou Créer ma vitrine | `name`, `status`, `trades`, `quartier`, `commune`, `phone`, `whatsapp_url`, `opening_hours` |
| `/vitrine/nouvelle`, `/vitrine/modifier` | professionnel, depuis `/vitrine` | Créer ma vitrine, ou Enregistrer | les mêmes et `location`, plus les communes et métiers |

La maquette Lovable n'a **aucun** de ces écrans de gestion : son langage est prolongé, pas copié.

## 2. Ce qui change au-delà des styles

- **Numéros du formulaire** : `PhoneField` (+224 fixe). La saisie part telle quelle, sans indicatif ; le serveur la normalise déjà (`accounts/phone.py`). Le numéro enregistré est prérempli « 622 12 34 56 ».
- **Horaires** : mots courts à l'écran (« Ouverture », « Ajouter une plage ») ; jour et plage restent dans le nom accessible, inchangé. L'erreur est affichée en tête de la rubrique.
- **« Aucune modification à enregistrer »** s'affiche près du bouton, et non en haut du formulaire.

## 3. Points mineurs de FE-017

1. Étape du code et SMS tardifs : « +224 622 12 34 56 » (`formatPhone`, déplacé dans `src/lib/phone.ts`).
2. Indicatif tapé avec tirets ou parenthèses retiré ; +224 s'efface devant un numéro étranger.
3. Carte de fidélité : `Motif variant="border"`, bande de 12 px reprise depuis chaque bord.
4. Profil en erreur : 1,5 rem sous « Réessayer ».
5. À 200 % : marges et pictogrammes réduits par requête de conteneur. Le numéro saisi tient dans le champ ; l'exemple grisé peut rester tronqué.
6. Parcours Playwright du profil : chargement, erreur, suppression, hors ligne.

## 4. Composants

- `Panels.module.css` : page, cartes et en-tête, partagés entre le profil et la vitrine.
- `ButtonLink` : lien à l'apparence de `Button`. `PanelMessage` : carte au motif avec titre.
- `TextField` : `announce={false}` quand le focus mène déjà à l'erreur.

## 5. Preuve rouge

c3d0a08 : 17 échecs et 378 réussites (dossiers visés), plus `phone.test.ts` dont le module n'existait pas.
- `ShopDesign` : action principale, rubriques, motif, indicatif, horaires (6 échecs)
- `fields` : indicatif tapé, numéro étranger (4)
- `ShopCreatePage`, `ShopEditPage`, `ShopPage`, `LoginPage` : attentes de numéro modifiées (6)
- `Motif` : cadre (1)

Écrits ou ajustés après le code : attentes de `LoginDirectCode` et `LoginResend` (« +224 » devant le numéro), bord rouge des heures et des listes, place de l'erreur d'horaires. Les parcours Playwright ont été écrits avant le code, mais leur échec n'a pas été constaté.

## 6. Corrections après la première revue QA

- **Curseur (majeur, introduit par FE-018)** : effacer le début d'un numéro envoyait le curseur à la fin. Les séparateurs de tête ne sont plus retirés que si le champ était vide ou avec l'indicatif.
- **Parcours intermittent (majeur)** : la mesure attend maintenant la liste des appareils.
- Preuve rouge, 5a575cf : 3 échecs unitaires (`stripPrefix`, curseur dans `fields`, préremplissage dans `ShopEditPage`) et 82 réussites ; 1 échec Playwright (numéro tronqué de 39 px à 200 %).
- Mineurs : numéro groupé et entier à 200 %, même pictogramme d'erreur partout. Fiche d'écran : le tableau du §1.

## 7. Points connus

- `/vitrine/photos` n'est pas redessinée : aucun lien n'y mène, et l'ajout de photos n'est pas disponible.
- « Les photos et l'activation de la vitrine arrivent bientôt » s'affiche aussi sur une vitrine active (texte d'origine, inchangé).
- FE-016, en cours, modifie aussi la connexion et le profil : conflits probables.
