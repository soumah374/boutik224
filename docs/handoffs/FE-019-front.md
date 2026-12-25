# Handoff FE-019 – La vitrine conforme au modèle Lovable

**Branche :** feat/FE-019-vitrine-modele (depuis `origin/main` 88b99c4)
**Statut :** QA APPROUVÉE

## 1. Écarts corrigés

| Écart avec `/vitrine/aissatou-diallo` | Correction |
|---|---|
| Motif de la photo remplacé en FE-017 | `PhotoMotif` : dessin, cadrage et couleurs du modèle |
| « Ma vitrine » en cartes, sans photo (FE-018) | même fiche que la vitrine publique (`ShopDetails`) |
| Client connecté, en démonstration : page `/vitrines` presque vide | vitrine d'exemple |
| Fiche de la vitrine de l'API 4 px trop bas | message vide de « Partager » sans marge |

## 2. Écran « Ma vitrine »

- **Pour qui, d'où :** professionnel, depuis la navigation ou le profil. **Action principale :** Modifier.
- **Données :** `GET /api/v1/shops/mine/`, lues par `parseShop` comme sur la page publique.
- **En plus du modèle :** statut, champs non renseignés, « Partager » et « Vue publique » si active, lien WhatsApp.
- **États :** ceux de FE-018, inchangés. Fermée : pas de barre.
- Horaires : ceux du jour, puis la semaine à la demande.
- Vitrine active : « Les photos arrivent bientôt. » ; le texte d'avant annonçait aussi l'activation.

## 3. Ce qui diffère encore du modèle, faute d'API

Description, note, badges, réalisations, annonces et avis n'existent pas dans l'API. En développement et avec `build:demo`, des exemples les remplacent, sauf la description et les annonces ; en production, rien n'est affiché. Modèle complet : `/shops/demo-aissatou`.

## 4. Preuve rouge

9b3b40a : 5 échecs, 392 réussites, plus `PhotoMotif.test.tsx` dont le module n'existait pas. Mots courts de la barre (« Modifier », « Vue publique ») : écrits **avant** leurs tests, après avoir vu les boutons sur trois lignes à 360 px.
Tests adaptés : `ShopPage` (horaires à déplier), `ShopEditPage` (plusieurs zones d'état), `AppShell` (client connecté).

## 5. À savoir

- L'aperçu Lovable est privé (401) : comparaison faite sur le code de la page et sur les cotes relevées en FE-010.
- Thème sombre : or sur lavande, comme le modèle (contraste 1,19, décor seul).
- « Retour » juste après une modification retire d'abord le message, puis quitte la page au second appui.

## 6. Corrections après la première revue QA (REJETÉ)

- **Bloquant** : à 200 %, les boutons collés en bas débordaient, y compris « WhatsApp » sur la vitrine publique (défaut antérieur). Pictogrammes masqués et largeur selon le mot ; `overflow()` (`e2e/helpers.ts`) contrôle maintenant cette barre.
- **Majeur** : plus d'« Ouvert maintenant » sur une vitrine fermée ou suspendue.
- Mineurs : métier absent du référentiel affiché par son code, numéro illisible signalé, note selon le statut, statut inconnu sans clé technique.
- Preuve rouge : 566af7f, 3 échecs unitaires (`suspended`, `closed`, valeurs illisibles) et 2 parcours (200 % à 320 et 360 px). Ce dernier test a été corrigé après le code : il comptait le pictogramme masqué. Vérifié ensuite : il échoue toujours avec l'ancienne feuille de style.
- Contre-revue (APPROUVÉ, 1 majeur antérieur à FE-019) : de 768 à 900 px environ, police agrandie, la boîte flottante sortait de l'écran. Largeur bornée à la fenêtre ; preuve rouge bd43beb.

## 7. Résultats

`npm run test:cov` 1255 verts (99,09 % des lignes, 92,54 % des branches) ; `npx playwright test` 220 verts ; `lint`, `typecheck`, `api:check` sans erreur ; JS initial 112 Ko gzip. Exécuté sous Node 21.
