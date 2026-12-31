# Rapport QA FE-023 – front

**Date :** 2026-12-31
**Commit examiné :** 099c630 (`git diff origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 2

**À faire valider par l'utilisateur** : M1. Le verdict suppose qu'un compteur indicatif peut compter parfois le propriétaire. Si le critère 5 doit s'entendre « jamais compté », il n'est pas rempli et M1 devient bloquant.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Signalements (vue, contacts, session, démonstration, stockage) | eaf96f3, 1e9140a | 44ef3fe | oui |
| Une vue après une relecture en échec puis réussie | 19366cf | 44ef3fe (déjà en place) | test de non-régression ajouté après, annoncé |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sans l'implémentation (code de production d'`origin/main`, tests de la tête) : `28 failed | 10 passed (38)`, soit les 27 échecs sur 37 annoncés plus le test de 19366cf. Le parcours Playwright « la visite puis les clics de contact sont signalés » échoue aussi sans l'implémentation (25 réussites, 1 échec). La correction 1e9140a rend les scénarios hors ligne plus stricts, sans les ajuster au code.

## 2. Résultats automatiques
Conteneur `node:22` (v22.24.0), sur une copie jetable du worktree.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage --maxWorkers=2` | 1486/1486, 77 fichiers ; lignes 99,23 %, branches 94,66 %, fonctions 97,7 % ; `useAudience.ts` 100 % |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Sécurité | `npm audit` | aucune dépendance changée. Production : 1 modérée. Avec le développement : 2 critiques, 2 hautes (vitest, tinypool, jsdom, parse5), antérieures |
| Contrat OpenAPI | `npm run api:generate` | aucune différence |
| Build / bundle | `npm run build` | réussi ; JS et CSS initiaux 118 691 octets en gzip (scripts de `public/` compris), limite 200 Ko |
| Playwright | `playwright test --workers=3` | 259/259 |
| Lighthouse | non lancé | configuration PWA inchangée |

Un premier passage de vitest a eu un échec hors tâche (`LoginBlocked.test.tsx`, sous charge) et deux suites non chargées parce que ma copie n'avait pas les référentiels du backend. Le passage complet ci-dessus est vert.

### Essai contre le vrai backend
Pile jetable (PostGIS, Redis, image `btk-img` avec le backend du worktree, `runserver`), build de production servi par `vite preview` avec son proxy, Chromium.

| Cas | Observé |
|---|---|
| Visiteur : affichage, « Appeler », « WhatsApp » au clavier | 3 `POST …/interactions/` → 202, sans jeton ; un visiteur dans chaque ensemble Redis |
| Propriétaire, chargement neuf (refresh conservé) | 3 POST → 202 **sans** jeton : traité en visiteur |
| Même chargement, « Ma vitrine » puis « Vue publique » | POST → 202 **avec** jeton |
| Propriétaire avec jeton (curl) | 202, non compté |
| Même appareil, sans puis avec compte non propriétaire (curl) | **2** visiteurs comptés |

`realizations/` répondait 500 sur cette pile sans stockage S3 configuré ; non analysé, hors tâche.

### Mutations (16, copie jetable)
13 détectées : `!isError` retiré, `isFetchedAfterMount` retiré, garde « une fois », contacts sans vue, démonstration signalée, WhatsApp compté comme appel, `key` par vitrine retirée, règle étendue à tout `/shops/…` (détectée hors des fichiers de la tâche, par les tests de session des réalisations), `keepalive` forcé partout, rafraîchissement sans accès, envoi toujours anonyme, erreur non rattrapée, plus une variante « une vue par module ».
Survivantes : M3 et M4 ci-dessous ; la règle sans `method === 'POST'` est équivalente (le contrat n'a que POST sur ce chemin).

### Session (`client.ts`)
- La règle ne vise que `POST /api/v1/shops/{id}/interactions/`. Elle envoie l'accès en mémoire ou rien, ne lit pas le refresh, n'appelle ni `refreshOnce` ni `endSession`, et ne rejoue pas : la session ne peut pas être perdue par ce chemin. Aucune boucle.
- `keepalive: source.keepalive` vaut `false` pour toutes les autres requêtes, rafraîchissement compris, comme avant. Aucun changement pour elles.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| 1. Une `view` par affichage | `audience.test.tsx`, « vue d'une vitrine » | oui (voir m2 pour le changement de session) |
| 2. Rien pour introuvable ou copie locale ; relecture réussie signalée | « vitrine … : rien », « copie gardée sur le téléphone » | oui ; retour depuis le cache correct mais non testé (M3) |
| 3. `call`/`whatsapp`, lien immédiat, `keepalive`, clavier | « contacts », `interactions.test.ts` | oui ; `keepalive` du hook non testé (M4) |
| 4. Aucun échec visible, ni déconnexion, ni boucle | « un échec ne se voit pas », « jeton expiré » | oui |
| 5. Client typé, propriétaire non compté | « session » | **partiel** (M1) |
| 6. Aucun signalement en démonstration | « démonstration », e2e | oui |
| 7. Aucune trace, bundle < 200 Ko | « aucune trace sur le téléphone », mesure | oui |

## 4. Problèmes
### [MAJEUR] M1 – Le propriétaire est compté quand la page n'a pas d'accès en mémoire
- **Où :** `frontend/src/api/client.ts:341-344`
- **Observé :** après un rechargement, ou en ouvrant à neuf le lien partagé de sa propre vitrine, le propriétaire connecté est envoyé sans jeton et compté (vérifié sur le vrai backend). La passation dit « une fois par jour et par type » : c'est en réalité une fois par jour, par type **et par couple adresse et navigateur**. Un changement de réseau (Wi-Fi, données, adresse d'opérateur qui change) le recompte. Les clics sont concernés aussi.
- **Attendu :** le critère « le propriétaire ne compte pas ».
- **Reproduire :** ouvrir `/shops/{sa vitrine}` à neuf en étant connecté ; la requête n'a pas d'`Authorization`.
- **Avis :** majeur et non bloquant. Le chemin prévu dans l'application (« Ma vitrine » puis « Vue publique ») est reconnu, les chiffres sont annoncés comme indicatifs, et les deux autres voies ont un coût : rafraîchir risque la session, ne rien envoyer perd tous les clients connectés après un rechargement. Retenir sur le téléphone l'identifiant de sa vitrine contredirait le critère 7. Le choix revient à l'utilisateur.

### [MAJEUR] M2 – Accès expiré : tous les signalements d'un compte connecté sont perdus
- **Où :** `frontend/src/api/client.ts:341-344`
- **Observé :** passé 15 minutes sans autre appel authentifié, chaque signalement reçoit 401 et disparaît, clics « Appeler » et « WhatsApp » compris. Les écrans publics ne font aucun appel authentifié : la perte dure tant qu'on y reste, et frappe les clients connectés, pas seulement le propriétaire.
- **Attendu :** un contact d'un client compté.
- **Reproduire :** `audience.test.tsx`, « jeton expiré : ni rafraîchissement ni déconnexion » (deux envois, deux 401).
- **Piste :** rejouer une fois sans jeton après 401 (au prix de M1), ou côté serveur ignorer un jeton expiré sur cette route en reconnaissant le compte. À trancher avec M1.

### [MAJEUR] M3 – Retour sur une vitrine déjà en cache : aucun test
- **Où :** `frontend/src/features/shop-public/PublicShopPage.tsx:80`
- **Observé :** remplacer `query.isFetchedAfterMount` par `query.isFetched` laisse les 163 tests des fichiers concernés au vert. Avec cette mutation, un retour sur une vitrine vue plus tôt, hors ligne, en panne ou retirée, signale à tort la copie. Le code actuel est correct (vérifié par une sonde temporaire : 3 échecs avec la mutation, aucun sans).
- **Attendu :** un test « vitrine 7, vitrine 8, coupure, retour sur 7 : rien ».
- **Reproduire :** appliquer la mutation puis `npx vitest run src/features/shop-public`.

### [MAJEUR] M4 – `keepalive` demandé par le hook : aucun test
- **Où :** `frontend/src/features/shop-public/useAudience.ts:34`
- **Observé :** supprimer `keepalive: true` laisse tous les tests au vert. `interactions.test.ts` passe lui-même l'option : il ne prouve que sa transmission par le client.
- **Attendu :** un test du signalement émis par l'écran (ou par le hook) avec `keepalive`.
- **Reproduire :** supprimer la ligne, puis `npx vitest run src/features/shop-public src/api`.

### [MINEUR] m1 – Clic sur la copie avant la réponse : perdu
- **Où :** `frontend/src/features/shop-public/useAudience.ts:48-53`
- **Observé :** en ligne sur réseau lent, un appui sur « Appeler » pendant que la copie est affichée n'est jamais envoyé ; la vue part ensuite, sans le clic (sonde : `["view"]`). Conforme au critère 2, mais sous-compte les visiteurs qui reviennent.

### [MINEUR] m2 – Connexion ou déconnexion pendant l'affichage : deux visiteurs comptés
- **Où :** `frontend/src/app/AppProviders.tsx` (cache recréé par session), `useAudience.ts:27`
- **Observé :** un changement de session, par un autre onglet, renvoie une `view` sous la nouvelle identité (sonde : une anonyme puis une avec jeton). La passation dit que « le serveur écarte les répétitions » : pas entre anonyme et compte (vérifié sur le vrai backend). Il en va de même d'un client vu après un rechargement puis avec son jeton. Une déconnexion du propriétaire le fait compter.

## 5. Tâches de suivi proposées
- Décision de l'utilisateur sur M1 et M2.
- FE-023-a : tests de M3 et M4.
- Corriger dans la passation les deux formules relevées (M1, m2).
- Hors tâche : mettre à jour vitest et jsdom (`npm audit`).

## Non vérifié
- Téléphone réel : passage vers l'application d'appel ou WhatsApp, effet de `keepalive`.
- Firefox et Safari ; Lighthouse ; schemathesis (backend inchangé).
- `runserver` et `vite preview`, pas la pile de production (gunicorn, proxy, `beat` et worker) : l'agrégation en base a été vérifiée avec BE-031.
