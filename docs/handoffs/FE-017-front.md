# Handoff FE-017 – Connexion, profil et vitrine d'après la maquette Lovable

**Branche :** feat/FE-017-design-connexion-profil (depuis `origin/main` 774988c)
**Statut :** PRÊT POUR QA

## 1. Écrans

| Écran | Changement |
|---|---|
| Connexion | étapes « Numéro » et « Code », carte à bande de motif, `PhoneField` (+224), `OtpInput` (un seul champ), boutons du design. Titre « Saisissez votre code » à la seconde étape |
| Profil | avatar et identité, rubriques en cartes, « Votre vitrine » pour un professionnel, deux colonnes dès 900 px |
| Vitrine | motif seulement : la fiche suivait déjà la maquette (FE-010) |

Le motif change aussi sur l'accueil, les cartes de fidélité, les états vides et `/style`.

## 2. Écarts voulus avec la maquette

1. **Motif** : dans la maquette, il est agrandi puis coupé, on n'en voit que des blocs. Dessin de la skill `boutik224-design-system`, à échelle fixe (12 px en bande, 48 px en grand format). Fond sombre `#2B3770` au lieu de lavande (contraste avec l'or de 1,19). **Revient sur le choix de FE-010 « l'image fait foi » pour le motif.**
2. **Code SMS** : un seul champ au lieu de six, pour le remplissage automatique.
3. **Deux étapes** au lieu de trois : le rôle vient du compte, il ne se choisit pas à la connexion.
4. **Téléphone** : étapes sur une ligne et pas de pictogramme, sinon « J'ai déjà un code » sort de l'écran (vu par `login-code.spec.ts` et `login-code-taps.spec.ts`).
5. **Pas repris, faute d'API** : quartier du client, résumé de fidélité, activité modifiable dans le profil (elle l'est dans « Ma vitrine »).

## 3. Composants partagés

- `TextField`, `OtpInput`, `FieldMessage` : `announce="alert"` pour une erreur qui répond à un envoi, annoncée une seule fois. Par défaut, rien ne change.
- `TextField` garde l'`aria-describedby` reçu ; `OtpInput` et `Button` transmettent leur `ref`.
- Variable `--motif-line` ajoutée dans les deux thèmes.

## 4. Preuves rouges

- 3cac0d8 : 9 échecs, 78 réussites (4 fichiers visés).
- Grand format du motif : 1 échec, 5 réussites.
- Écrit après le code : les corrections de hauteur et de débordement, trouvées par les parcours Playwright (12 échecs, 172 réussites au premier passage).

## 5. Tests existants modifiés

- `LoginResend.test.tsx` : la description du champ commence par « Indicatif +224 » ; un délai fixe de 150 ms, qui a échoué une fois sous charge, est remplacé par une réponse retenue.
- `Motif.test.tsx`, `tokens.test.ts` : nouveau dessin, nouveau fond sombre.

## 6. Revue de design

- Captures : connexion (numéro, erreur, code) et profil d'un professionnel, 360/768/1280 px, clair et sombre ; 200 % à 360 px. Regardées une par une pour une partie seulement (360 clair et sombre, 768 sombre, 1280, 200 %). Non versées au dépôt ; `SHOTS_DIR=… npx playwright test connexion-profil` les refait.
- axe : aucune violation. JavaScript initial : 111,8 Ko gzip (limite 200).
- Non capturés : profil en chargement, en erreur et hors ligne (couverts par des tests unitaires) ; panneau de suppression du compte ; écran bloqué (couvert par `login-blocked.spec.ts`).

## 7. Points connus

- À 200 %, des mots longs se coupent (« Communica-tions »).
- FE-016, en cours, modifie aussi `LoginPage.tsx` et `ProfilePage.tsx` : conflits probables pour la seconde fusionnée.
