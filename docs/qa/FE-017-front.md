# Rapport QA FE-017 – front

**Date :** 2026-12-25
**Commit examiné :** 2086ae3 (base origin/main 774988c)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 8

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Connexion, profil, motif | 3cac0d8 | 0bc4ea9 | oui |
| Motif grand format à taille fixe | e3aba3d | 2086ae3 | oui |

Preuve d'échec initiale : rejouée sur les deux commits `test(...)`. 3cac0d8 : 9 échecs, 78 réussites (4 fichiers) ; e3aba3d : 1 échec, 5 réussites. Conforme au handoff, qui ne donne toutefois que les totaux (MINEUR 8).

Tests modifiés dans des commits `feat` : description du champ préfixée par « Indicatif +224 » (justifié), délai fixe remplacé par une réponse retenue (justifié), axe lancé fenêtre agrandie dans le nouveau parcours (justifié et commenté). `stryker` non lancé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 1207 verts (64 fichiers) ; lignes 99,07 %, branches 92,62 % |
| Lint / format | `npm run lint` | vert |
| Typage | `npm run typecheck` | vert |
| Sécurité (audits) | `npm audit` | `--omit=dev` : 1 modérée. Avec dev : 12, dont 2 hautes et 2 critiques (vitest, tinypool, jsdom, parse5). Aucune dépendance modifiée par FE-017 |
| Migrations | – | sans objet |
| Contrat OpenAPI | `npm run api:check` | vert, aucun endpoint ni champ ajouté |
| Bundle / Lighthouse | `npm run build` | JS initial 111,97 Ko gzip ; Lighthouse non lancé |
| Playwright | `npx playwright test --workers=5` | 184 verts |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Étapes, carte, +224, six cases, une action principale | LoginDesign.test.tsx ; e2e connexion-profil-maquette | oui |
| Comportement de connexion inchangé | suites Login*.test.tsx ; e2e login-* | oui (voir MINEUR 1 et 2) |
| Profil : en-tête, cartes, deux colonnes, une action principale | ProfileDesign.test.tsx ; e2e à 1280 px | oui (deux colonnes : vérifié à l'œil) |
| Motif lisible, taille fixe, indigo profond | Motif.test.tsx, tokens.test.ts | oui (réserve MINEUR 3) |
| 360/768/1280, deux thèmes, 48 px, axe, 200 % | e2e connexion-profil-maquette, et contrôles QA ci-dessous | oui |
| Aucun endpoint, champ ni dépendance | diff, `api:check` | oui |

### Contrôles exploratoires (scripts temporaires, supprimés)
- Saisie tapée et collée : national, +224, 00224, « (+224) », 224 sans +, français, nord-américain.
- Blocage 429 maintenu pour le même numéro en national, +224, 00224 et 224.
- Focus, comparé à un build d'origin/main, à la souris et au clavier : champ du code à l'arrivée, après le 429, après « L'équipe m'a donné un nouveau code » ; champ du numéro après « Changer de numéro ». Identique.

## Revue de design
- Capturés à 360/768/1280, clair et sombre : panneau de renvoi, écran bloqué, panneau de suppression, profil en chargement, en erreur et hors ligne. À 200 % : numéro en erreur, renvoi, suppression. Aussi : profil hors ligne sans données, carte de fidélité, fiche vitrine de démonstration, accueil (motif). Une partie des captures a été regardée ; aucune n'est conservée.
- axe (WCAG 2.2 AA) : aucune violation. Seule la bonne pratique `page-has-heading-one` est signalée en chargement, erreur et hors ligne sans données du profil.
- Aucun débordement de page. Boutons et liens de 48 px ; cases et boutons radio touchables par leur ligne de 48 px. Focus visible au clavier sur le profil.
- Aucune couleur en dur dans les nouvelles feuilles de style.

## 4. Problèmes
### [MINEUR] 1. Le numéro affiché après l'envoi n'a plus d'indicatif
- **Où :** frontend/src/components/ui/PhoneField.tsx:21 ; frontend/src/features/auth/LoginPage.tsx:201
- **Observé :** « +224622123456 » saisi devient « 622123456 » ; l'étape du code et les avis de SMS tardif affichent ce numéro nu (avant : la saisie telle quelle).
- **Attendu :** « +224 622 12 34 56 ».
- **Reproduire :** `/connexion`, saisir +224622123456, « Recevoir le code ».

### [MINEUR] 2. Retrait de l'indicatif imparfait
- **Où :** frontend/src/components/ui/PhoneField.tsx:21
- **Observé :** tapé caractère par caractère, « +224-622-12-34-56 » laisse « -622-12-34-56 » (et « +224 622… » garde une espace en tête) ; « (+224) 622 12 34 56 » reste tel quel à côté du +224 fixe ; un numéro étranger s'affiche « +224 | +33 6… ».
- **Attendu :** séparateurs et parenthèses retirés avec l'indicatif.
- **Reproduire :** taper ces valeurs dans le champ du numéro.

### [MINEUR] 3. Bordure de la carte de fidélité : le motif reste coupé
- **Où :** frontend/src/components/ui/Motif.tsx:11 ; frontend/src/components/ui/LoyaltyCard.module.css:8-23
- **Observé :** dessin de 96 × 48 px dans un cadre de 12 à 16 px : on ne voit que des fragments. La fiche vitrine, elle, est lisible.
- **Attendu :** une échelle de bande dans le cadre de la carte.
- **Reproduire :** `/style` (version de démonstration), carte encadrée à 360 px.

### [MINEUR] 4. Profil en erreur : « Réessayer » collé à la carte suivante
- **Où :** frontend/src/features/profile/ProfilePage.tsx:44-49 ; frontend/src/features/profile/Profile.module.css:282
- **Observé :** aucun espace entre le bouton « Réessayer » et la carte « Communications ».
- **Attendu :** même espacement qu'entre les cartes.
- **Reproduire :** faire répondre 500 à `GET /api/v1/me/`, ouvrir `/profil` à 360 px.

### [MINEUR] 5. À 200 %, des mots se coupent au milieu
- **Où :** frontend/src/features/auth/Login.module.css:80 ; frontend/src/features/profile/Profile.module.css:4
- **Observé :** « Envoye / r le nouvea / u » dans le panneau de renvoi, « définitiveme / nt » à la suppression, « Communica / tions » (connu) ; l'exemple du numéro est tronqué (« Exempl »).
- **Attendu :** retour à la ligne entre les mots (réduire marges et pictogrammes des boutons).
- **Reproduire :** `/connexion`, police à 200 % à 360 px, « J'ai déjà un code » puis « Recevoir un nouveau code par SMS ».

### [MINEUR] 6. Périmètre « vitrine » à confirmer avec l'utilisateur
- **Où :** docs/tasks/FE-017.md:1
- **Observé :** seul le motif de la fiche publique change ; `/vitrines` et `/vitrine` ne sont pas retouchés.
- **Attendu :** confirmation que la demande « vitrines » visait la fiche publique.
- **Reproduire :** `git diff --stat origin/main..HEAD`.

### [MINEUR] 7. États du profil hors des parcours de rendu
- **Où :** frontend/e2e/connexion-profil-maquette.spec.ts:117
- **Observé :** chargement, erreur, hors ligne et panneau de suppression sans contrôle de rendu (vérifiés à la main pendant cette revue).
- **Attendu :** les ajouter au parcours.
- **Reproduire :** lire le parcours.

### [MINEUR] 8. Handoff incomplet
- **Où :** docs/handoffs/FE-017-front.md:30-35
- **Observé :** totaux de l'échec initial sans la sortie ; pas de fiche d'écran (skill boutik224-ux-ecrans).
- **Attendu :** sortie des échecs et fiche d'écran.
- **Reproduire :** lire le handoff.

## 5. Tâches de suivi proposées
- MINEUR 1 à 5 et 7 dans une tâche de finition.
- Mettre à jour les dépendances de test signalées par `npm audit` (hors FE-017).
