# Rapport QA FE-007 – front

**Date :** 2026-12-23
**Commit examiné :** 5fc6c70 (branche `feat/FE-007-accueil`, diff contre `feat/FE-006-composants-style`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 8

Exécution dans un worktree temporaire, retiré ensuite, sous Node 21.0.0. Rien n'a été installé globalement.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat / fix | Rouge rejoué |
|--------------|-------------|-------------------|--------------|
| Réserves FE-006 | 190bf46 | 5e5b2b6 | 5 échecs, 106 verts |
| Coquille et accueil | 8a67aca, da24009 | dcc5258 (puis c8df87e) | 14 échecs, 665 verts, 2 imports introuvables |

Ordre respecté ; preuve d'échec du handoff conforme au rejeu. Les retouches de tests après le rouge sont des ajouts de simulations, des `act` et un ciblage sur `main`. da24009 assouplit deux contrôles e2e (lien d'annonce mesuré sur sa carte, axe sur la page déployée) ; le second est déclaré et contrôlé au §2. Plusieurs comportements livrés n'ont aucun test (MAJEUR 1).

### Mutations manuelles (vitest ; Stryker non installé)
27 mutants, 14 tués, 13 survivants.
- Tués : départ volontaire (3), reconnexion sur `/vitrine/nouvelle`, seuil de 15 km, refus de position, validation du cache, écriture du cache, métiers non touchables en production, section « Profil », motif unique, `selectionchange`, élément déjà `inert`.
- Survivants : voir MAJEUR 1 et MINEUR 7.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Contrat OpenAPI | `npm run api:check` | OK, aucun diff |
| Lint, format, typage | `npm run lint`, `npm run typecheck` | OK |
| Tests + couverture | `npm run test:cov` | 46 fichiers, 730 verts ; 98,71 % lignes, 92,57 % branches |
| Playwright | `npx playwright test` | 81 verts |
| Build | `npm run build`, `build:demo` | OK ; JS initial 101,38 Ko gzip (< 200) ; précache 561 Kio, 23 entrées |
| Démonstration en production | recherche dans `dist/` et test e2e | absente |
| Sécurité | `npm audit` | 12 alertes (2 critiques, 2 hautes), même total qu'avant ; `--omit=dev` : 1 modérée |
| Lighthouse | non lancé (non installé) | – |

### Poids d'une première visite, service worker actif et précache terminé
Mesure QA : proxy comptant tous les octets envoyés, devant `vite preview`, Chromium Pixel 5, référentiels réels compressés.

| Cache HTTP | Requêtes | Corps | En-têtes | Total |
|------------|----------|-------|----------|-------|
| `vite preview` par défaut | 38 | 233,0 Ko | 9,5 Ko | environ 243 Ko |
| `/assets/` immuables | 38 | 233,0 Ko | 10,5 Ko | environ 244 Ko |

**La limite de 300 Ko du §8 est respectée.** La crainte du handoff (§4) n'est pas confirmée : le précache réutilise le cache HTTP (304), il n'ajoute qu'environ 65 Ko. Réserves :
- La mesure suppose la compression en production. Aucune configuration de serveur n'a été vérifiée ; sans compression, le précache seul pèse 561 Kio.
- La marge est d'environ 57 Ko. Les vraies photos la consommeront. Remède à prévoir avec elles : sortir du précache les écrans professionnels et le fragment `schemas` (40 Ko, inutile à l'accueil).

## 3. Couverture des critères d'acceptation
| Critère | Test / contrôle QA | OK |
|---------|--------------------|----|
| Parcours visiteur sans compte | QA : 6 adresses, seuls `ref/communes` et `ref/trades` appelés, sans `Authorization` ; avec un refresh enregistré, aucun rafraîchissement | oui |
| Retour après connexion | `LoginRedirect.test.tsx` ; QA : `/vitrine/nouvelle`, `/vitrine/photos`, `/PROFIL`, `/profil/` | oui (requête et ancre perdues) |
| Pas de redirection ouverte | QA : 5 `from` hostiles forgés dans l'historique, aucune sortie du site | oui, sans test (MAJEUR 1) |
| Paramètres hostiles | QA : balises, `__proto__`, 5 000 caractères, encodage invalide : aucune erreur de page | oui |
| Déconnexion, suppression | tests de composants ; QA : retour arrière et « Profil » après déconnexion | oui |
| Position après appui seulement, ni envoyée ni gardée | QA : 0 appel avant appui ; aucune requête ni clé de stockage avec les coordonnées | oui |
| Refus, loin, introuvable, absente | `HomePage.test.tsx` | oui |
| Délai et imprécision | `timeout` 10 s sans test ; précision ignorée | **partiel** (MAJEUR 2) |
| `localStorage` public, corrompu, périmé | QA : 9 valeurs corrompues ou anciennes | oui, sauf date future (MINEUR 4) |
| États « Bientôt », aucun endpoint inventé | `AppShell.test.tsx`, `api:check`, lecture | oui ; tuiles de métiers ambiguës (MAJEUR 3) |
| 360, 768, 1280 px, clair et sombre | e2e ; QA : aussi 320 px, axe tous les tiers d'écran, Tab et Maj+Tab | oui : aucun débordement, aucun focus masqué |
| Un seul motif | tests et captures | oui |
| Réserves FE-006 (mineurs 1, 2, 3, 5) | rouge rejoué, mutants tués | oui ; mineur 4 (message inerte sous une fenêtre) non traité |

Axe à plusieurs défilements : seules des alertes `target-size` sur un élément à moitié sous la barre basse (« Tous les métiers », cartes d'annonce). Comportement attendu d'une barre collée, non retenu.

## 4. Problèmes

### [MAJEUR] 1. Règles importantes sans aucun test
Le comportement actuel est correct, mais le casser ne fait échouer aucun test vitest, et les parcours e2e ne les exercent pas (lecture).
- `frontend/src/features/auth/authApi.ts:25` : remplacer le filtre par `from.length > 0` passe. La règle « chemins internes seulement » n'est pas testée.
- `frontend/src/api/client.ts:41-43` : retirer `ref/communes` ou `ref/categories` des routes publiques passe. Le handoff §5 l'annonce ; avec une session à renouveler, l'accueil rafraîchirait et pourrait la perdre.
- `frontend/src/components/layout/AppShell.tsx:29` : retirer `leaving.set(false)` passe. Après une déconnexion, « Profil » ramènerait toujours à l'accueil : connexion impossible sans recharger.
- **Reproduire :** appliquer chaque mutation puis `npx vitest run` (730 verts).
- **Attendu :** un test par règle, avant fusion de préférence.

### [MAJEUR] 2. « Près de chez moi » ignore la précision de la position
- **Où :** `frontend/src/features/home/useNearMe.ts:30-36`.
- **Observé :** avec `accuracy` à 20 000 m, l'écran affirme « Quartier le plus proche : Bambeto, Ratoma. » et remplit les deux listes. Une position par antenne-relais sur un téléphone d'entrée de gamme donne ce cas.
- **Attendu :** au-delà d'un seuil (par exemple 2 km), ne rien choisir ou dire que la position est imprécise.
- **Reproduire :** Playwright, `setGeolocation({latitude: 9.60123, longitude: -13.61234, accuracy: 20000})`, appuyer sur le bouton.

### [MAJEUR] 3. En production, les métiers ont l'air de boutons et ne font rien
- **Où :** `frontend/src/features/home/TradeGrid.tsx:50`, `Home.module.css` (`.trade`).
- **Observé :** neuf cartes blanches bordées, identiques aux boutons de la démonstration. Un appui ne produit rien et aucun mot ne dit « bientôt » dans cette section.
- **Attendu :** une apparence non cliquable (sans carte ni bordure) ou une ligne « La recherche par métier arrive bientôt ».
- **Reproduire :** `npm run build && npm run preview`, toucher « Coiffure ».

### [MAJEUR] 4. Toujours non vérifié sous Node 22
- **Où :** `frontend/package.json` (`engines`). Aucune CI frontend.

### [MINEUR] 1. Une position tardive écrase les choix faits entre-temps
- **Où :** `useNearMe.ts:35`, `useHomeFilters.ts:11-30` (`setSearchParams` part de l'adresse du rendu au moment de l'appui).
- **Observé :** appui, puis saisie « boubou » et « Chercher », puis réponse de position : `q` disparaît de l'adresse (démonstration). De même, une commune choisie à la main pendant l'attente est remplacée.
- **Attendu :** appliquer la position sur l'adresse courante. À corriger avant de brancher la recherche.

### [MINEUR] 2. `/vitrine/nouvelle` hors ligne : squelette sans fin
- **Où :** `ShopCreatePage.tsx:32` (`extraPending={mine.isPending}`, requête en pause hors ligne).
- **Observé :** référentiels enregistrés, réseau coupé, navigation interne : titre, squelette « chargement », bandeau, aucun message propre à l'écran.
- **Attendu :** dire qu'il faut le réseau.
- Lecture du code, non reproduit : `ShopCreatePage.tsx:20` remplace aussi un formulaire en cours de saisie si une relecture de `/shops/mine/` (retour du réseau) exige une reconnexion.

### [MINEUR] 3. Filtre `from` : antibarre et tabulation acceptées
- **Où :** `authApi.ts:25`.
- **Observé :** `/\evil.example` ou `/<tab>/evil.example` passent le filtre ; la navigation échoue et la personne reste sur `/connexion` après un code juste. Aucune sortie du site. `from` ne vient que de l'application : non exploitable en l'état.

### [MINEUR] 4. Copie datée du futur jamais relue
- **Où :** `referentialsApi.ts:29`.
- **Observé :** `at` dans le futur (horloge du téléphone en avance puis corrigée) : aucun appel à `/ref/communes/`, l'ancienne liste reste. Borner à `Date.now()`.

### [MINEUR] 5. Démonstration : filtres incohérents
- **Où :** `demo/HomeDemo.tsx:64-68`.
- **Observé :** `?commune=nimporte` vide les annonces alors que la liste affiche « Toute la ville » ; le quartier choisi ne filtre pas.

### [MINEUR] 6. Retour après connexion sans requête ni ancre
- **Où :** `RequireAuth.tsx`. `/vitrine/photos?x=1#h` revient à `/vitrine/photos`. Sans effet aujourd'hui.

### [MINEUR] 7. Autres gardes sans test
Mutants survivants : attente de `/shops/mine/`, garde `mounted`, `timeout` de géolocalisation, types du `centroid` en cache, `initialDataUpdatedAt`, reprise au retour du réseau (`RefZone`), `replace: true`, remise à zéro du quartier, message « trouvé » périmé, dépliage d'un métier caché.

### [MINEUR] 8. Reste de FE-006
Message temporaire inerte pendant une fenêtre (`useModal.ts`) : non traité.

## 5. Avis visuel (captures et §2, §10)
- Réussi : enseigne indigo et bande de motif reconnaissables, palette chaude, texte très lisible, un seul motif, bouton principal visible sans défiler, sombre et clair propres, aucun cliché du §2.
- En retrait : l'accueil de production ressemble à une maquette d'attente. Deux cadres en pointillés « bientôt », dont celui de la recherche qui imite un champ, sous le titre « Que cherchez-vous ? » alors qu'on ne peut rien chercher.
- « Un marché bien tenu » n'est porté que par la bande : le reste est une grille d'icônes assez générique. Sans photos, « les photos sont les vedettes » n'est pas jugeable ; en démonstration, les grands pictogrammes sur fond d'or se répètent et pèsent plus que les titres et les prix.
- À 1280 px : mise en page juste mais étirée (recherche et navigation très larges, vide à droite des listes).

## 6. Non vérifié
Node 22, vrai téléphone Android (invite de position, dont une invite ignorée), vraie 3G, Firefox, Safari, lecteur d'écran réel, plein soleil, Lighthouse, Stryker, backend réel, compression et cache du serveur de production, installation PWA (manifeste sans icônes).

## 7. Tâches de suivi proposées
1. (FE, de préférence avant fusion) Tests des trois règles du MAJEUR 1.
2. (FE) Précision de la position ; position appliquée sur l'adresse courante.
3. (FE) Apparence des métiers et de la recherche « bientôt ».
4. (FE) Hors ligne sur `/vitrine/nouvelle`, filtre `from`, date de la copie.
5. (FE/Ops) Compression et cache en production, Node 22, CI frontend.

---

# Seconde revue

**Date :** 2026-12-23
**Commits examinés :** e9187c4 à 37f6810 (`feat/FE-007-accueil`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 4

Worktrees temporaires, Node 21.0.0.

## TDD
e9187c4 (tests) puis d8afdb1, 860d7b3 (tests ajustés : titre, code `token_not_valid`), 18de74b (correctif). Rouge rejoué sur e9187c4 : **15 échecs, 743 verts**, comme annoncé. Aucune assertion affaiblie.

## Résultats
| Vérification | Résultat |
|--------------|----------|
| `api:check`, lint, typage, `build`, `build:demo` | OK |
| `test:cov` | 46 fichiers, 758 verts ; 98,72 % lignes, 92,83 % branches |
| Playwright complet | 83 verts |
| Première visite `/`, précache terminé (proxy comptant les octets) | 183,5 Ko (< 300) |
| JS initial gzip | 101,4 Ko (< 200) |

## Réserves de la première revue
| Réserve | État | Contrôle |
|---------|------|----------|
| MAJEUR 1, trois règles sans test | levée | mutants tués (`from`, route publique `ref/communes`, `leaving.set(false)`) |
| MAJEUR 2, précision | levée | seuil 2 000 m, mutant tué |
| MAJEUR 3, métiers d'apparence cliquable | levée | captures : liste sur fond sable, un « bientôt » |
| MAJEUR 4, Node 22 | **non levée** | Node 22 absent, pas de CI frontend |
| MINEUR 1, 3, 4, 5, 6 | levées | rouge rejoué, mutants tués |
| MINEUR 2, `/vitrine/nouvelle` hors ligne | **partielle** | voir MAJEUR 2 ci-dessous |
| MINEUR 7, gardes sans test | partielle | déclaré au handoff |
| MINEUR 8, message inerte sous une fenêtre | non levée | déclaré au handoff |

## Problèmes

### [MAJEUR] 1. Node 22 toujours non vérifié (reprise)
`frontend/package.json` (`engines`).

### [MAJEUR] 2. Le formulaire de création disparaît à la coupure, la saisie est perdue
- **Où :** `frontend/src/features/shop/ShopCreatePage.tsx:22-31` (introduit par 18de74b).
- **Scénario :** `GET /shops/mine/` échoue (500 ou délai) : le formulaire s'affiche quand même. La personne saisit le nom. Le réseau tombe : `unknown && !online` remplace le formulaire par « Il faut le réseau… ». Au retour du réseau, le champ est vide.
- **Attendu :** un formulaire déjà affiché reste monté (le handoff l'affirme).
- **Reproduire :** MSW 500 sur `/shops/mine/`, taper « Mon atelier », `navigator.onLine=false` + événement `offline`, puis `online`. Observé : champ disparu, puis valeur `""`.

### [MAJEUR] 3. En production, l'action principale de l'accueil ne mène à rien
- **Où :** `frontend/src/features/home/HomePage.tsx:43-48`, `QuartierPicker.tsx:87-96`.
- **Observé :** « Près de chez moi » (seul bouton terre rouge) et les listes Commune / Quartier remplissent l'adresse et affichent « Quartier choisi… ». Aucun contenu n'en dépend en production. Le handoff annonce « sans bouton sans effet ». Non relevé à la première revue.
- **Attendu :** masquer ce bloc tant que la recherche n'existe pas, ou dire que le choix servira plus tard et ne pas en faire l'action principale.

### [MINEUR] 1. Professionnel hors ligne
Après rechargement hors ligne, `/vitrine`, `/profil`, `/vitrine/nouvelle`, `/connexion` affichent « Impossible d'afficher la page. Vérifiez votre réseau, puis réessayez. » avec « Réessayer ». C'est honnête, et la session n'est pas touchée. Mais :
- avec les en-têtes de `vite preview` (revalidation), cela vaut **aussi pour un écran déjà ouvert**, contrairement au handoff (« jamais ouvert ») ; la production dépendra du cache HTTP, non vérifiable ;
- le message « Il faut le réseau pour créer votre vitrine » n'est donc visible que si l'écran était déjà chargé dans la page ;
- au retour du réseau, rien ne reprend sans appui (le bouton recharge, cela fonctionne).

### [MINEUR] 2. Gardes encore sans test
`replace: true`, `initialDataUpdatedAt`, attente de `/shops/mine/`.

### [MINEUR] 3. Apparence non cliquable des métiers vérifiée par un attribut seulement
Remplacer `styles.tradeList` par `styles.trades` (`TradeGrid.tsx:29`) laisse vitest vert (`data-clickable` seul est testé).

### [MINEUR] 4. Message temporaire inerte sous une fenêtre
Inchangé.

## Avis visuel
L'accueil de production est nettement mieux : titre en enseigne, plus de faux champ, un seul « bientôt », métiers lisibles. Il reste une page d'attente : hors des deux listes, rien n'est faisable (MAJEUR 3). À 1280 px, la moitié basse est vide.

---

# Troisième revue

**Date :** 2026-12-23
**Commits examinés :** ee80fb6 à 7b348c5 (`feat/FE-008-vitrine-publique`), partie accueil et écrans professionnels
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 2 · MINEUR : 2

Worktree temporaire, Node 21.0.0. Résultats automatiques sur la tête c98ca52 (lot compris) : voir `FE-009-front.md` §2.

## TDD
Rouge rejoué sur ee80fb6 : **28 échecs, 876 verts**, comme annoncé. a27f0b1 retouche des tests avec le correctif (libellé, erreurs simulées) sans affaiblissement.

## Réserves de la seconde revue
| Réserve | État | Contrôle |
|---------|------|----------|
| MAJEUR 2, formulaire retiré à la coupure | levée | mutant `!opened &&` tué |
| MAJEUR 3, action principale sans effet | **non levée** : remplacée par une action sans issue | voir BLOQUANT |
| MINEUR 1, message hors ligne | levée | mutant du profil tué |
| « Près de chez moi » honnête | levée | secondaire, texte exact, mutant tué |
| Node 22 | non levée | |

## Problèmes

### [BLOQUANT] 1. « Créer ma vitrine » mène tout visiteur à un refus certain
- **Où :** `frontend/src/features/home/HomePage.tsx:77-88` ; `frontend/src/features/shop/ShopCreatePage.tsx:41-48` (aucun contrôle du rôle) ; règle serveur `backend/apps/shops/services.py:90`.
- **Observé :** visiteur sans compte, accueil de production, « Créer ma vitrine », connexion par SMS, formulaire complet, envoi : `403 not_professional`, « Seuls les comptes professionnels peuvent créer une vitrine. ». Tout compte créé par OTP a le rôle `client` ; `PATCH /me/` refuse `role` et aucun endpoint ne permet de devenir professionnel. Même résultat pour un client déjà connecté. `GET /shops/mine/` répond 404 (pas 403) : rien n'arrête la personne avant la saisie.
- **Attendu :** ne pas proposer ce parcours à qui ne peut pas l'achever. Au choix : retirer le bloc ; ou dire sur l'accueil qu'un compte professionnel est nécessaire et comment l'obtenir ; et, connecté avec `role !== 'pro'` (`GET /me/`), remplacer le formulaire par cette explication. Demander au backend un moyen de devenir professionnel (choix du profil, §6.5).
- **Reproduire :** `npm run build && npm run preview`, simuler verify (200), `shops/mine/` (404), `POST shops/` (403 `not_professional`), suivre le parcours. Reproduit sous Playwright, API simulée (backend réel non lancé ; règle lue dans le code et le contrat).

### [MAJEUR] 1. Un professionnel qui a déjà une vitrine remplit le formulaire pour rien
- **Où :** `ShopCreatePage.tsx:50-60` : `mine.data` non nul n'est pas traité.
- **Observé :** le bloc de l'accueil ouvre un formulaire vide ; le refus (409) n'arrive qu'à l'envoi.
- **Attendu :** rediriger vers `/vitrine`.
- **Reproduire :** `shops/mine/` en 200, toucher « Créer ma vitrine ».

### [MAJEUR] 2. En production à 360 x 740, l'action principale n'est pas visible
- **Où :** `HomePage.tsx:77-88` ; `frontend/e2e/home.spec.ts:55-58`.
- **Observé :** « Créer ma vitrine » est sous les métiers, hors du premier écran. Le test « l'action principale se voit sans défiler » vérifie « Près de chez moi », devenu secondaire.
- **Attendu :** §10 ; test portant sur l'action marquée `data-primary`.

### [MINEUR] 1. `extraPending` sans test
`ShopCreatePage.tsx` : remplacer `!opened && mine.isPending` par `mine.isPending` laisse vitest vert.

### [MINEUR] 2. Page de connexion muette sur la création de compte
Le visiteur arrivé par « Créer ma vitrine » ne lit que « Connexion » ; ancien style, sans choix du profil (§6.5).
