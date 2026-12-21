# Rapport QA BE-023 – backend

**Date :** 2026-12-21
**Commit examiné :** cb85eeb (branche feat/BE-023-qr-code-lien-court, au-dessus de c5b925f)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Génération, droits, images, redirection, falsification, rotation, lien court, service de vérification, configuration, journaux, migration | e013717 | 86430b5 | oui |
| Quota ouvert si Redis tombe, masquage par le handler réel, refus en production (https, clés) | 86430b5 (test ajouté avec le code) | 86430b5 | non : tests écrits après coup (annoncé dans le handoff) |

Preuve d'échec initiale : présente dans le handoff (39 failed / 11 passed). Non rejouée : un retour au commit e013717 dans ce worktree a été jugé trop risqué (vérification refusée par le garde-fou de l'environnement). Les chiffres ne sont donc pas confirmés. Le commit e013717 ne touche que `test_qr.py` (aucun code de production), et le diff e013717 → 86430b5 sur les tests se limite à : Host forgé autorisé via `ALLOWED_HOSTS=["*"]` (test plus exigeant), `.qr_version` remplacé par `.version`, et trois tests ajoutés. Aucune assertion affaiblie, aucun skip ni xfail.

Mutation manuelle (tests de `test_qr.py`, mutants annulés ensuite) :
| Mutant | Résultat |
|--------|----------|
| Version non comparée dans `verify_qr_token` | tué |
| Quota retiré de `/q/` | tué |
| Troncature de la signature à 64 bits | tué |
| Verrou de ligne retiré de `rotate_qr` | tué (le test de concurrence détecte des versions en double) |
| Séparation de domaine `shop-qr:v1:` retirée | SURVIT (voir MINEUR 1) |

## 2. Résultats automatiques
Pile Docker isolée boutik-be023 ; l'image contient segno 1.6.6 et un `uv.lock` identique (même empreinte que celui du dépôt).
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 936 passed, 2 warnings ; couverture 98,57 % (qr.py, qr_views.py, public_urls.py à 100 %) |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 251 fichiers formatés |
| Typage | `mypy .` | OK, 251 fichiers |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | aucune alerte. `pip-audit` non lancé (hors ligne) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis diff avec `openapi/schema.yml` | identique ; `/s/{code}/` et `/q/{token}/` présents ; 0 ligne supprimée par rapport à la base (ajouts seuls, pas de rupture) |
| Migration 0002 sur données existantes | 25 vitrines créées, retour à 0001, application de 0002, retour, ré-application | 25 codes distincts, `qr_version`=1, contrainte UNIQUE et NOT NULL posées, aller-retour sans erreur |
| Décodage du QR | aucun décodeur disponible (ni PIL, ni cv2, ni zbar) | non vérifié ; seule l'égalité d'octets avec `segno.make(qr_url)` est testée |
| schemathesis, Lighthouse, Playwright | | non applicable ou non lancé (pas d'API exposée hors pile isolée) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Le QR renvoie vers la vitrine | `test_qr_token_redirects_to_the_shop_page`, `test_png_image_encodes_the_qr_url`, `test_svg_image_encodes_the_qr_url`, `test_redirect_target_never_comes_from_the_host_header` | oui |
| Jeton falsifié refusé | `test_tampered_signature_is_refused`, `test_token_of_another_shop_cannot_be_retargeted`, `test_tampered_version_is_refused`, `test_malformed_tokens_are_404_not_500`, `test_token_signed_with_another_key_is_refused` | oui, avec réserve (MAJEUR 1 : formes non canoniques acceptées) |
| Jeton révoqué refusé | `test_rotation_revokes_the_old_token_and_keeps_the_short_link`, `test_verify_qr_token_refuses_tampered_revoked_and_inactive_tokens` | oui |
| Génération ; rotation ; lien court résolu | `test_owner_gets_short_link_and_qr_url`, `test_concurrent_rotations_are_serialized`, `test_short_link_redirects_to_the_shop_page` | oui |
| Lien court avec entrée hostile | aucun test sur `/s/` | non (BLOQUANT 1) |

## 4. Problèmes
### [BLOQUANT] Un code court contenant un octet NUL produit une erreur 500 sur la route publique
- **Où :** `backend/apps/shops/api/qr_views.py:176` (appel de `services.resolve_short_code`) et `backend/apps/shops/services.py:268` (filtre ORM sur une chaîne non validée).
- **Observé :** `GET /s/%00/` par un anonyme lève `DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes`, soit une 500 et une trace d'erreur dans les journaux. La route sœur `/q/` valide le format par expression régulière et renvoie 404 ; `/s/` ne valide rien avant la requête SQL. `test_malformed_tokens_are_404_not_500` ne couvre que `/q/`.
- **Attendu :** 404 identique à un code inconnu pour toute entrée, comme annoncé (« refus indiscernables »). Valider le format du code (longueur 8, alphabet défini dans `qr.py`) avant d'interroger la base règle aussi l'économie d'une requête.
- **Reproduire :** test client Django `client.get("/s/%00/")` avec une vitrine existante, ou `curl 'http://localhost:8011/s/%00/'` sur la pile de dev. Impact : bruit d'alerte et de journaux déclenchable sans compte ; aucune donnée exposée.

### [MAJEUR] Jetons non canoniques acceptés (chiffres Unicode, zéros en tête)
- **Où :** `backend/apps/shops/qr.py:38` (`\d` accepte les chiffres Unicode en Python 3) et `qr.py:90` (`int()` les convertit).
- **Observé :** pour un jeton valide, remplacer l'identifiant par ses chiffres arabo-indiens, ajouter des zéros en tête de l'identifiant ou de la version donne toujours une redirection 302. La signature est recalculée sur les entiers, donc ces variantes passent. `+` et la version négative sont bien refusés. Il n'y a pas de contournement de la révocation ni de falsification possible, mais le handoff affirme « pas de malléabilité » et c'est faux : un même QR a plusieurs représentations valides.
- **Attendu :** une seule forme acceptée. Utiliser `[0-9]` (ASCII) et refuser les zéros en tête, ou comparer le jeton reçu à `make_token(id, version)`. Raison concrète : BE-032 appliquera un anti-doublon et des quotas ; toute logique indexée sur la chaîne du jeton (liste de blocage, quota, cache) se contournerait avec les variantes.
- **Reproduire :** test client Django : récupérer `qr_url`, dériver la forme `00<id>.<version>.<signature>`, `client.get("/q/<forme>/")` renvoie 302.

### [MINEUR 1] Séparation de domaine non testée
- **Où :** `backend/apps/shops/qr.py:73` (préfixe `shop-qr:v1:`).
- **Observé :** retirer le préfixe laisse les 56 tests verts. Aucun vecteur de test (jeton connu pour une clé de test) ne verrouille le format. Un futur changement de format passerait inaperçu et invaliderait tous les QR imprimés.
- **Attendu :** un test avec un jeton attendu figé.

### [MINEUR 2] `PUBLIC_BASE_URL` peu validée
- **Où :** `backend/config/settings/prod.py:9`, `backend/apps/shops/qr.py:87`.
- **Observé :** seul le préfixe `https://` est contrôlé en production. Une valeur du type `boutik224.example` (hors prod) fabrique une redirection relative (`Location: boutik224.example/shops/<id>`). Valeur forgeable uniquement par l'exploitant, pas par un client ; Host et X-Forwarded-Host n'ont aucun effet (400 ou cible inchangée, vérifié).
- **Attendu :** valider schéma et hôte dans `check_configuration` (pas de chemin, pas d'identifiants).

### [MINEUR 3] Collision du code court mal signalée
- **Où :** `backend/apps/shops/services.py:88` et `backend/apps/shops/qr.py:61`.
- **Observé :** `unique_short_code` vérifie puis laisse la contrainte UNIQUE trancher ; une collision lors d'un `create_shop` concurrent lèverait `IntegrityError`, converti en `ShopAlreadyExistsError` (message faux). Probabilité d'environ n / 8,5·10^11 par création : négligeable aujourd'hui.
- **Attendu :** réessayer en cas de collision sur `short_code` seulement.

### [MINEUR 4] Trois tests écrits après le code
- **Où :** `backend/apps/shops/tests/test_qr.py` (fail-open Redis, masquage par handler réel, refus en production), commit 86430b5.
- **Observé :** assumé par le handoff (branches ajoutées pour la couverture), mais l'ordre test avant feat n'est pas respecté pour ces trois comportements.

### [MINEUR 5] Qualité de la clé de signature
- **Où :** `backend/apps/shops/qr.py:42-55`.
- **Observé :** seule la longueur (32 caractères) et la distinction avec quatre autres clés sont contrôlées. `FIELD_ENCRYPTION_KEYS` n'est pas comparée. Une clé de 32 caractères identiques est acceptée. Risque faible (la clé est fournie par l'infrastructure).

### Points examinés sans défaut
- Signature : HMAC-SHA256, 128 bits, `hmac.compare_digest`, clé obligatoire sans valeur par défaut, démarrage refusé si clé courte ou réutilisée, jeton absent de la base.
- Rotation : verrou de ligne vérifié par mutant ; ancien jeton 404 ; ancienne image remplacée ; `Cache-Control: no-store` sur les liens, les images et les redirections.
- Droits : 401 anonyme, 403 autre utilisateur y compris images, vitrine non active introuvable via `/s/` et `/q/` (même 404 JSON que pour un code inconnu), vitrine réactivée : même jeton à nouveau valide (comportement voulu).
- Journaux : accès, `django.request` (404) et `django.server` montrent `/q/[REDACTED]/`, y compris sans slash final et avec le chemin encodé ; le code court reste visible (public). L'événement `shop.qr_rotated` ne contient que identifiant et version.
- Redirection : cible bâtie depuis `PUBLIC_BASE_URL`, jamais depuis l'en-tête ; `Referrer-Policy: no-referrer`.
- Version : une version au-delà de 2^31 est refusée (404) ; la rotation à 2 147 483 647 lève une erreur de base (théorique, non traité).
- Frontières de modules : aucun import de modèle d'une autre application ajouté ; seuls `apps.core` et le `User` déjà utilisé par les vues.
- Incohérence 400 (service) contre 404 (route) : voulue et documentée ; le service ne distingue pas les causes.

## 5. Hypothèses du handoff à faire trancher par l'utilisateur (CdC F-12 absent du dépôt)
1. Route frontend de la vitrine `{PUBLIC_BASE_URL}/shops/<id>` : à confirmer.
2. Le site public route `/s/*` et `/q/*` vers ce backend (hors `/api/v1`), `PUBLIC_BASE_URL` étant cet hôte : à confirmer côté infrastructure.
3. Pas de date d'expiration du jeton : valide jusqu'à rotation. À confirmer.
4. Lien court stable après rotation : choix cohérent, à valider.
5. QR obtenu avant activation (propriétaire), vitrine fermée refusée : à valider.
6. Compte propriétaire anonymisé (BE-015) : sa vitrine active reste visible et les deux liens continuent de rediriger (vérifié). Le produit doit dire si l'anonymisation doit fermer ou suspendre la vitrine.
7. QR partagé publiquement = jeton public. Il ne suffit pas, seul, à prouver une prestation réelle : toute personne qui photographie ou reçoit l'image peut le présenter. BE-032 devra ajouter au minimum : compte client authentifié et téléphone vérifié, refus de l'auto-transaction, anti-doublon 1 par jour, quota par compte sur le jeton, comparaison de la forme canonique du jeton (MAJEUR 1), et idéalement une preuve de présence (par exemple un second facteur côté boutique, comme la confirmation par code SMS de BE-033, ou un jeton à durée courte). À arbitrer par l'utilisateur.

## 6. Tâches de suivi proposées
- BE-023-a : corriger le BLOQUANT 1 et le MAJEUR 1, avec tests (un test `/s/` sur entrées hostiles, un test de canonicité du jeton), puis MINEUR 1.
- Valider `PUBLIC_BASE_URL` et la clé (MINEUR 2, 5), réessai sur collision (MINEUR 3).
- Existant, non recompté : le quota par IP dépend de `TRUSTED_PROXY_COUNT` (BE-001-a). Par défaut (0) derrière un proxy, tous les visiteurs partagent un seuil de 120 requêtes par minute, risque de 429 généralisé sur les scans de QR ; fail-open si Redis tombe (voulu pour une lecture publique).
- Codes courts : environ 40 bits, énumération impraticable avec le quota et sans conséquence (ils mènent à une page publique).
- Non vérifié : lecture réelle du QR par un scanner, comportement derrière un vrai reverse proxy, `pip-audit`, retour au commit rouge e013717.
