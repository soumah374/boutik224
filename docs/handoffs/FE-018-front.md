# Handoff FE-018 – « Vitrines » et « Ma vitrine » dans le langage de la maquette

**Branche :** feat/FE-018-design-vitrines (depuis `origin/main` 16c2ece)
**Statut :** PRÊT POUR QA

## 1. Écrans

| Route | Présentation | États |
|---|---|---|
| `/vitrines` | carte au motif ; « Vous avez déjà une vitrine ? » pour un visiteur | rôle en cours de lecture, rôle inconnu, hors ligne |
| `/vitrine` | nom et statut, actions, « Informations » et « Horaires d'ouverture » en cartes (deux colonnes dès 900 px) | chargement, erreur, 403, sans vitrine, non professionnel, fermée, hors ligne |
| `/vitrine/nouvelle`, `/vitrine/modifier` | quatre rubriques : activité, lieu, horaires, contact | chargement, erreurs sous les champs, message général, envoi en cours |

La maquette Lovable n'a **aucun** de ces écrans de gestion : son langage est prolongé, pas copié.

## 2. Ce qui change au-delà des styles

- **Numéros du formulaire** : `PhoneField` (+224 fixe). L'envoi passe à la forme nationale (« 622 12 34 56 »), que le serveur normalise déjà (`accounts/phone.py`).
- **Horaires** : mots courts à l'écran (« Ouverture », « Ajouter une plage ») ; jour et plage restent dans le nom accessible, inchangé. L'erreur est affichée en tête de la rubrique.
- **« Aucune modification à enregistrer »** s'affiche près du bouton, et non en haut du formulaire.

## 3. Points mineurs de FE-017

1. Étape du code et SMS tardifs : « +224 622 12 34 56 » (`formatPhone`, déplacé dans `src/lib/phone.ts`).
2. Indicatif tapé avec tirets ou parenthèses retiré ; +224 s'efface devant un numéro étranger.
3. Carte de fidélité : `Motif variant="border"`, bande de 12 px reprise depuis chaque bord.
4. Profil en erreur : 1,5 rem sous « Réessayer ».
5. À 200 % : marges et pictogrammes réduits par requête de conteneur. L'exemple du numéro reste tronqué dans le champ.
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

## 6. Points connus

- `/vitrine/photos` n'est pas redessinée : aucun lien n'y mène, et l'ajout de photos n'est pas disponible.
- « Les photos et l'activation de la vitrine arrivent bientôt » s'affiche aussi sur une vitrine active (texte d'origine, inchangé).
- FE-016, en cours, modifie aussi la connexion et le profil : conflits probables.
