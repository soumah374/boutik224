# Rapport QA BE-031 – backend

**Date :** 2026-12-30
**Commit examiné :** 253db4c (`git diff 6f1d02b..HEAD`, branche `feat/BE-031-vitrine-publique-compteurs`)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 4 · MINEUR : 5

Hors d'une transaction de test, aucune vue ni aucun clic ne peut être enregistré : la route répond 500.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Vitrine publique, compteurs, déduplication, lecture par le propriétaire | 5aefe2b | 77d2b87 | oui (un seul couple pour toute la tâche) |

Preuve d'échec initiale présente et cohérente : **non** (absente du handoff). Rejoué sur 5aefe2b : rouge, mais par une seule `ImportError` (`cannot import name 'audience'`), aucun comportement n'a échoué séparément. Voir MAJEUR 4.

Le commit feat retouche un test (`test_nothing_identifies_the_visitor` : clés limitées à `*audience*`, plus une assertion de présence) ; justifié par la clé en clair du limiteur général, signalée dans le handoff.

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture (suite complète) | `pytest --cov --cov-fail-under=90` | 5373 passés, 2 ignorés, 98,58 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | 0 erreur ; 476 fichiers conformes |
| Typage | `mypy .` | 0 erreur sur 476 fichiers |
| Sécurité | `bandit -c pyproject.toml -r . -q` | code 0 (sans `-c`, les tests sont inclus et le code vaut 1) |
| Audit des dépendances | `pip-audit` | non lancé (appel externe) |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate` puis `diff` | identique à `openapi/schema.yml` |
| Client TypeScript | `openapi-typescript` vers un fichier temporaire puis `cmp` | identique à `schema.d.ts` |
| schemathesis | — | non lancé |

Mutations (copie neuve, `test_audience.py`) : propriétaire compté, chiffres non effacés, vitrine fermée comptée, vitrine non publique acceptée, quota commun à toutes les adresses sont détectées. Verrou de la vitrine retiré : **non détectée** (26 passés).

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| La vitrine publique n'expose pas les données privées | `test_the_public_page_exposes_only_public_fields` | oui |
| Un visiteur compté une fois par jour | `test_a_visitor_counts_once_a_day_for_each_shop` | **non en réel** (BLOQUANT) ; contournable (MAJEUR 2) |
| Compteurs incrémentés par le bus, rejeu sans effet | `test_an_interaction_is_counted_by_the_bus_not_by_the_request` | **non en réel** (BLOQUANT) ; consommateur correct |
| Vitrine suspendue, fermée, compte désactivé : 404 | `test_a_shop_that_is_not_public_answers_404` | oui |

Vérifié en plus, sur une copie où le BLOQUANT est corrigé : 30 comptages simultanés donnent 30 ; 20 signalements identiques simultanés donnent 1 événement ; 25 courses entre consommateur et suppression du compte sans interblocage ni chiffre recréé ; les 26 tests du module passent ; `X-Forwarded-For` forgé sans effet avec `TRUSTED_PROXY_COUNT=0`.

Vie privée : la base et l'outbox ne portent que vitrine, type, jour et compte ; le journal d'accès ne porte ni adresse, ni navigateur, ni compte ; les clés de la fonction ne contiennent que des HMAC (réserve : MAJEUR 1). Le limiteur général, antérieur à la tâche, garde en revanche `throttle:anon:<adresse>` en clair pendant sa fenêtre.

## 4. Problèmes

### [BLOQUANT] Tout nouveau signalement répond 500 et n'est jamais compté
- **Où :** `backend/apps/shops/audience.py:68-81` (`record_interaction`), appelée par `api/audience_views.py:79`
- **Observé :** `publish_event` est appelée hors transaction (`ATOMIC_REQUESTS=False`, ni la vue ni le service ne sont atomiques). Elle lève `OutboxError`. Première requête : 500, outbox vide. La clé Redis de déduplication étant déjà posée, la deuxième répond 202 sans rien publier : la visite est perdue pour la journée. Tous les compteurs restent à zéro.
- **Attendu :** 202, un événement `shop.interaction` dans l'outbox ; en cas d'échec de l'écriture, le visiteur ne doit pas rester marqué comme compté.
- **Cause du faux vert :** `pytestmark = pytest.mark.django_db` enveloppe chaque test dans une transaction, qui satisfait le contrôle de `publish_event`.
- **Reproduire :** ajouter ce test dans une copie de `apps/shops/tests/`, puis le lancer.
  ```python
  @pytest.mark.django_db(transaction=True)
  def test_qa_real_transaction():
      shop = ActiveShopFactory()
      client = client_for(None)
      client.raise_request_exception = False
      url = f"/api/v1/shops/{shop.pk}/interactions/"
      first = client.post(url, {"kind": "view"}, format="json")
      second = client.post(url, {"kind": "view"}, format="json")
      print(first.status_code, second.status_code, OutboxEvent.objects.count())
      assert first.status_code == 202
  ```
  Obtenu : `500 202`, aucun événement `shop.interaction`, `OutboxError: publish_event() doit être appelé dans une transaction`.
- **Piste :** avec `@transaction.atomic` sur `record_interaction`, la même requête répond 202 et écrit 1 événement (essai sur une copie). Garder un test en `transaction=True`.

### [MAJEUR 1] La même empreinte suit le visiteur d'une vitrine à l'autre et d'un jour à l'autre
- **Où :** `audience.py:54-57` (`Visitor.fingerprint`), `audience.py:61`
- **Observé :** le HMAC ne contient ni le jour ni la vitrine. Sur deux vitrines et deux jours, les trois clés `shop:audience:<jour>:<vitrine>:view:<empreinte>` portent la **même** empreinte. Un accès à Redis (ou à sa sauvegarde) donne la liste des vitrines consultées par une même personne. Avec `BLIND_INDEX_KEY` (la clé des numéros), c'est réversible en pratique : les identifiants de compte s'énumèrent, comme les adresses IPv4 croisées avec les navigateurs courants.
- **Attendu :** empreinte propre à la vitrine et au jour, par exemple `blind_index(f"audience:{day}:{shop_id}:...")`, avec un test qui compare les clés.
- **Reproduire :** deux signalements sur deux vitrines, le même visiteur, le même jour, puis `get_redis().keys("shop:audience:2*")` : même suffixe.

### [MAJEUR 2] Changer d'en-tête `User-Agent` gonfle les compteurs
- **Où :** `audience.py:57`, `config/settings/base.py:42`
- **Observé :** une seule adresse, 400 navigateurs différents : 300 réponses 202 et 300 événements en une heure, puis 429. Soit jusqu'à 7200 « visiteurs » par jour sur une vitrine, pour chaque type, depuis une seule adresse ; plus avec plusieurs adresses ou des préfixes /64. Le propriétaire déconnecté peut ainsi gonfler ses propres chiffres.
- **Attendu :** plafonner aussi le nombre de visiteurs anonymes distincts comptés par adresse, vitrine, type et jour (assez haut pour les adresses partagées des opérateurs), et dire dans le contrat que les chiffres sont indicatifs.
- **Reproduire :** 300 appels avec `HTTP_USER_AGENT=f"ua-{i}"` et le même `REMOTE_ADDR`, puis compter `OutboxEvent` (en variant le temps par tranches de 100 à cause de la limite générale de 120 par minute).

### [MAJEUR 3] Un anonyme écrit dans le flux d'événements métier, sans plafond global ni purge
- **Où :** `audience.py:81` ; `apps/core/services.py` (`relay_pending_events`, lots de 100) ; `OUTBOX_RELAY_INTERVAL=5.0`
- **Observé :** chaque visite comptée ajoute une ligne `OutboxEvent`, puis une ligne `ProcessedEvent` ; aucune des deux tables n'est purgée (aucune tâche trouvée). Le relais traite les événements dans l'ordre d'arrivée, au plus 20 par seconde (72 000 par heure), dans la même file que les transactions et les suppressions de compte. 240 adresses au quota suffisent à saturer ce débit et à retarder les événements métier ; le trafic légitime s'en approche aussi.
- **Attendu :** au choix, à trancher : compteurs agrégés hors de l'outbox (Redis puis report périodique), file séparée et priorité aux événements métier, ou au minimum purge des lignes publiées et traitées et plafond global.
- **Reproduire :** `grep -rn "OutboxEvent\|ProcessedEvent" backend/apps --include=*.py | grep delete` (aucun résultat) ; lecture du relais.

### [MAJEUR 4] Handoff sans preuve du rouge ni résultats de vérification
- **Où :** `docs/handoffs/BE-031.md`
- **Observé :** aucune sortie d'échec initial, aucune commande ni résultat (tests, couverture, lint, typage, schéma), et « compteurs via le bus » présenté comme couvert alors que la route n'a jamais fonctionné hors test. La suite complète n'avait pas été lancée sur la branche.
- **Attendu :** sortie du rouge, commandes et résultats, et un essai de la route sur la pile réelle.

### [MINEUR 1] Le verrou de la vitrine n'est protégé par aucun test
- **Où :** `audience.py:88`. Sans `select_for_update()`, les 26 tests passent. Attendu : un test de concurrence avec la suppression du compte. `no_key=True` éviterait en outre de bloquer les insertions qui référencent la vitrine.

### [MINEUR 2] La déduplication est posée avant la publication
- **Où :** `audience.py:61-81`. Même après correction, une écriture ou une validation qui échoue laisse le visiteur marqué pour la journée. Attendu : retirer la clé en cas d'échec, ou la poser de sorte qu'un échec ne coûte pas la visite.

### [MINEUR 3] Les signalements entament les budgets partagés d'une adresse
- **Où :** `audience.py:66-75`, vue sans `throttle_classes`. Les répétitions consomment le quota de 300 par heure avant la déduplication, et chaque signalement compte aussi dans la limite anonyme de 120 par minute, commune aux lectures de pages. Derrière une adresse d'opérateur partagée, des visites sont perdues et des pages peuvent répondre 429.

### [MINEUR 4] Requêtes inutiles sur le chemin public
- **Où :** `api/audience_views.py:72`. `_shop_or_404` charge quartier, métiers et photos pour ne lire que `is_public` et le propriétaire : 5 requêtes pour un signalement répété, 6 pour un nouveau. `selectors.get_shop_row` suffit.

### [MINEUR 5] Contrat incomplet
- **Où :** `api/audience_views.py:56-70` et `:90-105`. `interactions/` accepte un jeton mais ne documente pas le 401 d'un jeton expiré (ni le 429 général) ; le paramètre `days` est publié sans minimum, maximum ni valeur par défaut exploitables par le client.

## 5. Tâches de suivi proposées
- Ne plus garder l'adresse IP en clair dans les clés `throttle:anon:*` (antérieur à la tâche).
- Purge des événements publiés et traités (antérieur à la tâche, aggravé par elle).
- Un test en `transaction=True` pour chaque route publique qui publie un événement.
- FE : appeler `interactions/` sans attendre la réponse, après correction du BLOQUANT.

## 6. Non vérifié
- `pip-audit` (appel externe) et `schemathesis`.
- Pile réelle complète (serveur, relais `beat`, RabbitMQ, worker) : le 500 est prouvé avec le client de test hors transaction ; le relais et le consommateur ne sont vérifiés que par appel direct de la tâche.
- Faux Redis seulement : ni persistance ni comportement d'un Redis réel.
- Performance sous charge (débit du relais déduit du code, non mesuré).
- Vitrine publique elle-même (BE-024-a, revue à part).
