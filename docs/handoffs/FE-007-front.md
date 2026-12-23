# Handoff FE-007 – Coquille de l'application et écran Accueil

**Agent :** frontend-react
**Branche :** feat/FE-007-accueil (depuis `feat/FE-006-composants-style`)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] Réserves de la seconde revue : annonces imbriquées (`DataTable`, `LoyaltyCard`, `QrCode`), sélection à 2 chiffres (`otpValue.ts`), gardes sans test, `RetryButton` (avec icône) partout, message « Code complet. Effacez pour corriger. » (plus de case active quand le code est complet).
- [x] Coquille (`src/components/layout/`) : en-tête avec nom de marque et bande de motif (10 px), navigation basse Accueil, Recherche, Cartes, Profil, bandeau « Hors ligne ». La bande disparaît dès qu'un autre motif est affiché.
- [x] Destinations non construites (`/recherche`, `/cartes`, `/shops/:shopId`, `/annonces/:id`) : « Bientôt disponible ». Adresse inconnue : accueil.
- [x] Accueil public sur `/` : recherche, commune et quartier, « Près de chez moi », métiers en pictogrammes, annonces récentes.
- [x] Recherche et annonces : données de démonstration (développement et `build:demo`), « Bientôt » en production, sans bouton sans effet.
- [x] Chargement, vide, erreur et hors ligne pour les communes et les métiers ; dernière copie gardée hors ligne.
- [x] Redirections adaptées (§6).

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Réserves QA | composant | `src/components/ui/*.test.tsx` |
| 2 | Coquille, destinations, un seul motif, hors ligne, axe | composant | `components/layout/AppShell.test.tsx` |
| 3 | Visiteur, clavier, position (accordée, refusée, introuvable, absente, loin, non envoyée), états des deux zones, stockage, production, démonstration | composant | `features/home/HomePage.test.tsx` |
| 4 | Un pictogramme pour chacun des 20 métiers du backend, repli neutre | unitaire | `features/home/tradeIcons.test.tsx` |
| 5 | Retour à la page demandée après connexion ; déconnexion et suppression | composant | `LoginRedirect.test.tsx`, `ProfilePage`, `DeleteAccount` |
| 6 | 360/768/1280 clair et sombre : débordement, cibles, texte, motif, navigation basse, axe ; position ; hors ligne avec service worker ; aucune démonstration livrée ; connexion et déconnexion | e2e | `e2e/home.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE)
```
190bf46  vitest src/components/ui : 5 échecs, 106 verts. Les 2 tests de garde passent sur le code
         existant et échouent garde retirée (mutation).
8a67aca  vitest : 14 échecs, 665 verts, plus 2 fichiers « Failed to resolve import »
         (./HomePage, ./tradeIcons). Playwright : serveur impossible à construire (tsc).
```

## 4. Résultat final (VERT), Node 21.0.0
```
npm run api:check   : OK, aucun diff
npm run lint        : OK
npm run typecheck   : OK
npm run test:cov    : 46 fichiers, 730 tests ; 98,71 % lignes, 92,64 % branches
                      features/home 99,69 % lignes ; components/layout 100 %
npm run build       : OK ; index 101,38 Ko gzip (Vite)
npx playwright test : 81 tests verts
npm audit --omit=dev: 1 modérée (i18next, déjà connue)
```

### Poids mesurés (build de production servi par `vite preview`, Chromium Pixel 5, service worker bloqué)
| Élément | Poids |
|---------|-------|
| Accueil complet, transféré (HTML, JS, CSS, 3 polices, référentiels réels compressés) | **170 Ko** (limite 300) |
| JS initial (gzip -9) | 101,3 Ko (limite 200) |
| Tout le JS de l'accueil (gzip -9) | 111,5 Ko |
| Polices latines | 50 Ko |
| Référentiels (communes et métiers réels, gzip) | 1,2 Ko |
| Précache PWA, en arrière-plan à la première visite | 561 Kio bruts, environ 224 Ko compressés (23 fichiers) |

Le précache n'est pas compté dans les 170 Ko : avec lui, une première visite peut dépasser 300 Ko au total (recouvrement avec le cache HTTP non mesuré).

## 5. Contrat d'API
Aucun changement, aucun endpoint ni champ ajouté. Seuls `/ref/communes/` et `/ref/trades/` sont appelés par l'accueil.
Le client n'envoie plus de jeton et ne lance plus de rafraîchissement pour `/ref/*` (publics, `security: [{}]`).

## 6. Écrans et parcours
| Parcours | Avant | Après |
|----------|-------|-------|
| `/`, adresse inconnue | profil (donc connexion) | accueil |
| Lien direct protégé sans session | connexion puis profil | connexion puis page demandée |
| Connexion ouverte directement | profil | inchangé |
| Déconnexion | connexion | accueil |
| Suppression du compte | connexion | accueil |
| Appareil courant déconnecté, session expirée | connexion | inchangé |

`/vitrine/nouvelle` interroge désormais `/shops/mine/` : c'est ce qui signale une session à renouveler avant la saisie, les référentiels étant devenus anonymes.

Captures : `/private/tmp/claude-501/s/974462269373/scratchpad/shots/fe007/` (dossier temporaire ; `SHOTS_DIR=<dossier> npx playwright test home` les régénère).

## 7. Demandes au backend
Attendus, déjà prévus : recherche (BE-030), annonces (BE-024).

**Nouvelle demande : un moyen de devenir professionnel** (choix du profil client, commerçant ou artisan, §6.5 du prompt UI). Absent du contrat : un compte créé par OTP a le rôle `client`, `PATCH /me/` refuse `role` (400), et `POST /shops/` répond alors 403 `not_professional`. Aucune tâche de `taches-backend.md` ne le couvre : BE-064 prévoit l'inscription d'un professionnel par un ambassadeur, sans dire comment un compte existant change de rôle ; BE-067 ne traite que les rôles internes. À créer et à rattacher (CdC F-02). Forme à proposer par le backend ; l'écran a besoin d'un appel authentifié pour choisir le profil, avec la liste des profils autorisés, les codes d'erreur `{code, message, details}` et le `role` à jour dans `GET /me/`. Tant qu'il n'existe pas, l'application ne propose pas de créer une vitrine à un non-professionnel.

## 8. Choix faits par défaut (réversibles, à confirmer)
1. « Près de chez moi » choisit le quartier au centre le plus proche (calcul sur le téléphone, 15 km au plus). Rien n'est envoyé ni enregistré. Les centres du référentiel sont approximatifs.
2. Commune, quartier, métier et recherche sont dans l'adresse (`?commune=…`), pas dans le stockage.
3. Copie hors ligne des communes et métiers dans `localStorage` (données publiques), et non dans le cache du service worker.
4. En production, les métiers se voient mais ne se touchent pas. 9 affichés, puis « Tous les métiers ».
5. La démonstration filtre les annonces sur l'accueil ; `/recherche` reste « Bientôt ».
6. Enseigne indigo (`--header-bg`, `--header-fg`, absents du §3).
7. Déconnexion vers l'accueil.
8. Annonces sans photo : pictogramme du métier sur fond d'or, sans motif ; deux colonnes à 360 px.

## 9. Points d'attention / dette connue
- Aucune vraie photo : les emplacements de métier en tiennent lieu.
- Axe passe sur la page déployée (fenêtre à la hauteur de la page) : au défilement, un bouton à moitié sous la barre basse serait signalé « target-size ».
- Les référentiels affichés hors ligne ne sont pas datés.
- Les écrans antérieurs (profil, vitrine) gardent leurs anciens boutons ; `/profil` a toujours deux actions principales.
- Manifeste PWA sans icônes (déjà connu).
- Non vérifié : Node 22, vrai téléphone Android (dont l'invite de position), vraie 3G, Firefox, Safari, lecteur d'écran réel, plein soleil, Lighthouse, backend réel. Aucune revue par un agent de relecture : relecture faite par l'auteur seulement.

## 10. Commits
- 190bf46 test(ui): annonces imbriquées, sélection à 2 chiffres, code complet, reprise (rouge) et gardes sans test
- 5e5b2b6 fix(ui): annonces imbriquées, code à 2 chiffres, retour sur code complet, reprise par RetryButton
- 8a67aca test(accueil): coquille, accueil visiteur, états, position, hors ligne et redirections (rouge)
- da24009 test(accueil): contraste de l'enseigne, isolement du stockage et contrôles de rendu ajustés
- dcc5258 feat(accueil): coquille de l'application et accueil public
- test(accueil): référentiels publics simulés et changements de réseau sous act
- docs(front): handoff FE-007

## 11. Corrections après le rapport QA (`docs/qa/FE-007-front.md`, approuvé avec réserves)

| Réserve | Correctif | Test |
|---------|-----------|------|
| MAJEUR 1, trois règles sans test | Aucun changement de ces règles | `LoginRedirect.test.tsx`, `client.test.ts`, `AppShell.test.tsx` |
| MAJEUR 2, précision ignorée | Au-delà de 2 000 m (ou précision absente) : aucun quartier choisi, « Position trop imprécise… » | `HomePage.test.tsx`, `home.spec.ts` |
| MAJEUR 3, métiers d'apparence cliquable | En production : liste sans carte ni bordure, et « La recherche par métier et les annonces arrivent bientôt. » | `HomePage.test.tsx` |
| MINEUR 1, réponse tardive | Appliquée à l'adresse courante ; un choix manuel dans les listes l'annule | `HomePage.test.tsx` |
| MINEUR 2, création hors ligne | « Il faut le réseau pour créer votre vitrine. » ; une relecture en échec ne retire plus le formulaire ouvert | `ShopCreatePage.test.tsx` |
| MINEUR 3, filtre `from` | Antibarre et caractères de contrôle refusés | `LoginRedirect.test.tsx` |
| MINEUR 4, copie datée du futur | Considérée comme périmée | `HomePage.test.tsx` |
| MINEUR 5, filtres de démonstration | Commune inconnue = toute la ville ; le quartier filtre aussi | `HomePage.test.tsx` |
| MINEUR 6, retour sans requête ni ancre | Gardées | `LoginRedirect.test.tsx` |
| MINEUR 7, gardes sans test | Ajoutés : page quittée, délai de 10 s, message « trouvé » périmé, centre mal typé, métier caché déplié | `HomePage.test.tsx` |

Mutations rejouées sur le MAJEUR 1, toutes tuées : filtre `from.length > 0` (7 échecs), retrait de `ref/communes`, `ref/categories` ou `ref/trades` des routes publiques (1 échec chacun), retrait de `leaving.set(false)` (1 échec). Rouge : commit e9187c4 (15 échecs vitest ; précache et position imprécise en échec sous Playwright).

Non fait : MAJEUR 4 (Node 22 absent, pas de CI) ; MINEUR 8 (message temporaire inerte sous une fenêtre : il n'est utilisé que par `/style`) ; aucun test dédié pour `replace: true`, `initialDataUpdatedAt`, l'attente de `/shops/mine/`.

### Avis visuel et précache
- Production : titre « Artisans et commerces de Conakry » (il ne promet plus une recherche), plus de faux champ ni de section d'annonces vide, un seul « bientôt ». La section « Annonces récentes » n'existe qu'en démonstration : ceci remplace le choix §1 « “Bientôt” en production ».
- Titre en enseigne peinte (cadre terre rouge, filet or), titres de section soulignés d'or, métiers sur fond sable. Aucun second motif.
- Démonstration : emplacements sans photo plus bas et neutres (plus de grands disques dorés).
- À partir de 1024 px : lieu à gauche, métiers et annonces à droite ; navigation basse bornée à 40 rem.
- Précache : sortis `LoginPage`, `ProfilePage`, les quatre écrans de vitrine, `ShopForm` et `schemas`. Conséquence : hors ligne, un de ces écrans jamais ouvert affiche « Impossible d’afficher la page. » Première visite complète, service worker actif et précache terminé : **183,5 Ko** (proxy comptant les octets, devant `vite preview` compressé), contre environ 243 Ko mesurés par la QA.

### Résultats (Node 21.0.0)
`api:check`, lint, typage, build : OK ; vitest 46 fichiers, 758 tests ; Playwright 83 tests.

## 12. Corrections après la seconde revue QA

| Réserve | Correctif | Test |
|---------|-----------|------|
| MAJEUR 2, formulaire retiré à la coupure | Une fois ouvert, le formulaire de création reste monté (coupure, retour du réseau, relecture) | `ShopCreatePage.test.tsx` |
| MAJEUR 3, action principale sans effet | En production, « Près de chez moi » est secondaire et dit : « Il choisit seulement votre quartier. La recherche n'est pas encore ouverte. » | `HomePage.test.tsx` |
| MINEUR 1, message hors ligne | Page non chargée : « Hors ligne. Cet écran a besoin du réseau. Reconnectez-vous, puis réessayez. » ; « Profil » et « Ma vitrine » sans données : « Hors ligne. Cet écran a besoin du réseau. » au lieu d'un squelette | `ErrorBoundary`, `ProfilePage`, `ShopPage` |

**Choix par défaut, réversible** : l'accueil de production reçoit un bloc « Commerçant ou artisan ? » avec « Créer ma vitrine » (seule action principale), qui mène à l'écran existant `/vitrine/nouvelle` (connexion demandée à ce moment-là). Sans lui, l'écran n'avait plus aucune action utile. À retirer quand la recherche arrivera, ou à la demande.

Non fait : Node 22 ; au retour du réseau, une page en échec attend toujours l'appui sur « Réessayer ».

## 13. Corrections après la troisième revue QA (accueil rejeté)
Remplace le « choix par défaut » du §12 : le bloc « Commerçant ou artisan ? » est retiré.

| Réserve | Correctif | Test |
|---------|-----------|------|
| BLOQUANT, parcours sans issue | Bloc retiré. `/vitrine/nouvelle` lit `GET /me/` avant tout : `role` autre que `pro` = explication à la place du formulaire, sans démarche ni contact inventés. Même explication sur `/vitrine` et `/vitrine/modifier` sans vitrine (plus de lien « Créer ma vitrine ») | `ShopCreatePage`, `ShopPage`, `ShopEditPage`, `HomePage` |
| MAJEUR 1, formulaire vide pour qui a une vitrine | Redirection vers `/vitrine` (« Vous avez déjà une vitrine ») tant que le formulaire n'est pas ouvert ; une fois ouvert, rien ne le retire | `ShopCreatePage.test.tsx` |
| Trouvé en corrigeant : après un 409 `shop_exists`, `/vitrine` pouvait relire « pas de vitrine » en mémoire | La lecture gardée est invalidée avant la redirection | `ShopCreatePage.test.tsx` (409) |
| MAJEUR 2, rien d'utile dans le premier écran | Production : titre, métiers, puis quartier. Aucun bouton principal (aucun n'aurait d'effet utile) ; l'action visible à 360 x 740 est « Tous les métiers (20) » | `HomePage.test.tsx`, `home.spec.ts` |
| Bas de page vide à 1280 px | Production : une colonne, les 20 métiers déployés (sans bouton), quartier dessous. La démonstration garde deux colonnes | idem |
| MINEUR 1, `extraPending` sans test | Test d'une relecture lente après ouverture | `ShopCreatePage.test.tsx` |
| MINEUR 2, connexion muette | « Première fois ? Votre compte est créé à la première connexion. » (contrat : `/auth/verify/`, `is_new_user`) | `LoginPage.test.tsx` |
| Gardes citées | `replace: true`, attente de `/shops/mine/`, apparence non cliquable des métiers (style calculé) ; `initialDataUpdatedAt` était déjà tué par un test existant | `HomePage`, `ShopCreatePage`, `home.spec.ts` |

Choix réversibles : à 360 px, « Votre quartier » passe sous le premier écran ; à 1280 x 800, « Près de chez moi » aussi.

Preuve du rouge : `c242b65`, `b644e54`, `6e1ad91` (vitest 18 échecs, 943 verts ; Playwright 9 échecs, 34 verts sur `home` et `cards`). Mutations rejouées, toutes tuées : `extraPending`, garde `opened`, contrôle du rôle, `replace`, `initialDataUpdatedAt`.

Résultats (Node 21.0.0) : `api:check`, lint, typage, `build`, `build:demo` : OK ; vitest 51 fichiers, 966 tests ; 98,97 % lignes, 93,97 % branches ; Playwright complet 125 tests ; JS initial 103,8 Ko gzip -9 (limite 200) ; précache 26 entrées, 434 Kio bruts ; première visite, service worker actif et précache terminé : `/` 204,2 Ko, `/shops/7` 203,6 Ko, `/cartes` 202,7 Ko (limite 300, `vite preview` compressé).

Captures refaites dans `/private/tmp/claude-501/s/974462269373/scratchpad/shots/validation/`.

Non fait : Node 22 (absent, pas de CI) ; message temporaire inerte sous une fenêtre. Non vérifié : backend réel (403 et rôles lus dans le contrat et simulés), vrai téléphone, 3G, Firefox, Safari, lecteur d'écran. Aucune revue par un agent de relecture.

### Commits de ces corrections (FE-007 à FE-009)
- c242b65 test(accueil): aucun parcours sans issue, rôle expliqué avant saisie, vitrine existante (rouge)
- b644e54 test(cartes): focus, annonce, place gardée, titre, petits écrans et gardes (rouge)
- 6e1ad91 test(connexion): la création du compte à la première connexion est dite (rouge)
- a8934ab test: parcours ajustés au contrôle du rôle, gardes hors ligne et borne de tampons rendues efficaces
- 86bc394 fix(accueil): plus de parcours sans issue, rôle et vitrine existante contrôlés avant la saisie
- b67b363 fix(cartes): focus annoncé, liste retrouvée au retour, titre et écrans bas
- 0ba357b fix(connexion): dire que le compte est créé à la première connexion
- docs(front): handoffs FE-007 à FE-009
