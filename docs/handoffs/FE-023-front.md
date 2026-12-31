# FE-023 – Passation : signaler les visites d'une vitrine

**Branche :** `feat/FE-023-signaler-visites` · **Statut :** PRÊT POUR QA · contrat inchangé (`api:generate` sans différence)

## Livré
- `useAudience.ts` : `view` à l'affichage d'une vitrine publique, `call` et `whatsapp` à l'appui sur les liens. `POST /api/v1/shops/{id}/interactions/` par le client typé, avec `keepalive`, sans attente ; les échecs sont ignorés.
- `ContactBar` : `onContact`, sans toucher au lien.
- `client.ts` : `keepalive` est désormais transmis à `fetch` (il était perdu) ; règle propre aux signalements, ci-dessous.

## Choix
- **Aucun rafraîchissement de session pour un signalement.** Le client ordinaire rafraîchit sans accès en mémoire ou sur 401. Ici, cela consommerait le jeton au moment où l'appel ou WhatsApp met la page en arrière-plan (risque de reconnexion forcée), pourrait fermer la session depuis un écran public, et contredirait la règle « la vitrine publique se lit sans toucher à la session ». La requête prend le jeton en mémoire s'il y en a un.
- **Conséquence à connaître, pour le critère « le propriétaire ne compte pas » :**
  - connecté avec un accès valable (parcours « Ma vitrine » puis page publique) : reconnu, non compté ;
  - après un rechargement ou un lien ouvert à neuf (session gardée, pas d'accès en mémoire) : envoyé **en visiteur**, donc un propriétaire peut se compter une fois par jour et par type ;
  - accès expiré (15 min) : 401, signalement perdu, sans rejeu anonyme.
  L'autre option, ne rien envoyer sans accès en mémoire, écarterait toujours le propriétaire mais perdrait aussi tous les clients connectés après un rechargement.
- **Copie du téléphone** : rien, ni vue ni clic, tant que le serveur n'a pas répondu pendant cet affichage (réseau lent compris). Une fois la vue partie, les clics comptent même si une relecture échoue ensuite.
- **Une vue par affichage** : un nouvel affichage (retour sur la vitrine, changement de session) la signale de nouveau ; le serveur écarte les répétitions.
- Chaque appui envoie une requête : répéter est sans effet côté serveur.
- **Démonstration** (`build:demo`) : aucun signalement, y compris sur une vitrine venue de l'API, ses boutons n'appelant personne. En développement, les signalements partent vers le backend local.

## Autres contacts directs
| Écran | Lien | Traitement |
|---|---|---|
| Vitrine publique (`ContactBar`) | `tel:`, WhatsApp | signalé |
| « Ma vitrine » (`ShopPage`) | WhatsApp | non : c'est le propriétaire |
| Vitrine d'exemple (`DemoShopPage`) | boutons fictifs | non |

## Limites
- Un contact hors ligne est perdu : rien n'est gardé sur le téléphone.
- Application lancée hors ligne : au retour du réseau, la vitrine n'est pas relue d'elle-même (TanStack Query se croyait en ligne ; comportement antérieur). La vue part après « Réessayer ».
- Ouverture par clic du milieu ou appui long sur le lien : non signalée.
- Un numéro copié à la main n'est évidemment pas compté.
- Non essayé contre un vrai backend ni sur un téléphone : l'effet réel de `keepalive` au passage vers l'appel n'est pas vérifié.

## Preuve rouge
- eaf96f3 : `Tests 26 failed | 10 passed (36)`.
- 1e9140a (scénarios hors ligne corrigés), rejoué sans l'implémentation : `Tests 27 failed | 10 passed (37)`. Les réussites sont les « rien ne part ».

## Mutations (copie jetable, 13 sur 13 détectées)
Copie du téléphone, panne, attente ou démonstration signalées ; contacts sans vue ; WhatsApp compté comme appel ; clic non signalé ; lien retenu ; erreur non rattrapée ; `keepalive` non transmis ; envoi toujours anonyme ; client ordinaire (rafraîchissement). La garde « une seule fois » retirée n'était d'abord **pas** détectée : test ajouté (19366cf).

## Critère → test (`audience.test.tsx`, sauf mention)
| Critère | Tests |
|---|---|
| 1. Une vue par affichage | bloc « vue d'une vitrine » (StrictMode, relecture, échec puis réussite, autre vitrine) |
| 2. Serveur seulement | « vitrine … : rien », bloc « copie gardée sur le téléphone » |
| 3. Contacts, lien immédiat, clavier | bloc « contacts » ; `interactions.test.ts` (`keepalive`) |
| 4. Échecs muets, sans rejeu | bloc « un échec ne se voit pas », « jeton expiré » ; `interactions.test.ts` |
| 5. Client typé, session | bloc « session » ; `interactions.test.ts` |
| 6. Démonstration | bloc « démonstration » ; `e2e/public-shop.spec.ts` |
| 7. Stockage, bundle | « aucune trace sur le téléphone » ; mesure ci-dessous |

## Résultats
Dans un conteneur `node:22`, vitest limité à deux processus.
- vitest : 1486 tests sur 1486, 77 fichiers ; 99,23 % des lignes, 94,66 % des branches ; `useAudience.ts` à 100 %.
- Playwright : 259 parcours sur 259, dont le nouveau « la visite puis les clics de contact sont signalés » ; la démonstration vérifie qu'aucun signalement ne part.
- `lint`, `typecheck`, `build`, `api:generate` (sans différence) : sans erreur.
- JavaScript et CSS initiaux : 118 146 octets en gzip (limite : 200 Ko).
