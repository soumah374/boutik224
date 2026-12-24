# FE-012 – En-tête avec une police agrandie

Suite de `docs/qa/FE-010-front.md` (contre-revue : MAJEUR et MINEUR C1). Branche `fix/FE-012-entete-police-agrandie`.

## Problème
La police du navigateur agrandie faisait sortir l'en-tête de l'écran, et toute la page défilait horizontalement : 29 à 214 px de trop à 360 px, 83 à 544 px à 768 px. Avec une police de 9 px, entre 720 et 767 px, « Profil » recouvrait le bouton de thème.

## Correctif (CSS seulement)
- `AppShell.module.css`, `.sign` : la rangée passe à la ligne au lieu de déborder.
- Libellé du bouton de thème masqué sous `21.4375rem` (343 px à la police normale, au lieu de 339) : plus tôt si la police est agrandie. Il reste lu par les lecteurs d'écran.
- « Profil » hors de la rangée : jamais sous 768 px, et seulement s'il a sa place (`72rem + 96px`).

À la police normale, l'en-tête reste sur une ligne de 72 px.

## Tests
`e2e/header-font-size.spec.ts` : 7 tailles de police (9 à 32 px), 23 largeurs (320 à 1440 px) dont le voisinage des seuils ; débordement, éléments hors écran, chevauchements, puis hauteur à la police normale.

Preuve rouge avant le code : `4 failed, 2 passed`, dont « 360 : déborde de 214 », « 768 : déborde de 544 ». Les deux verts sont des garde-fous (police normale).

## Après la revue QA
- MAJEUR 1 (deux lignes de 340 à 343 px, police normale) et MINEUR 1 (« Profil » hors écran à 10 et 11 px) : corrigés, tests vus en échec d'abord.
- MINEUR 2 : le seuil en rem a son test ; le retour à la ligne de la navigation, inutile, est retiré.
- MINEUR 3 (mot « Sombre » masqué dès 17 px sur petit téléphone) et MINEUR 4 (liens de moins de 48 px de large de 9 à 11 px, préexistant) : laissés.
- Le test mesure désormais l'en-tête et non la page : à 32 px sur 320 px, le contenu de l'accueil déborde de lui-même (préexistant).

## Résultats (Node 21.0.0)
`npm test` 1097 verts ; Playwright 164 verts ; lint et typage sans erreur.

## Limites
- Police à 32 px sur 360 px : les mots « Appeler » et « WhatsApp » sortent de leur bouton. Préexistant, hors périmètre.
- L'en-tête sur deux ou trois lignes prend plus de hauteur.
- Non vérifié : Firefox, Safari, zoom de texte d'Android, appareil réel.
