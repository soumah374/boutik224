# Handoff FE-019 – La vitrine conforme au modèle Lovable

**Branche :** feat/FE-019-vitrine-modele (depuis `origin/main` 88b99c4)
**Statut :** PRÊT POUR QA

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
