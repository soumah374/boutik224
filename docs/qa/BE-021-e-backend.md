# Rapport QA BE-021-e – backend

**Date :** 2026-12-30
**Commit examiné :** `d4b27cc` (diff `d3c2132..HEAD` seulement ; BE-021-d a sa propre revue)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

Seuils et destinataire validés par le responsable du projet : non rediscutés.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Reprise des purges | `4998afc` | `8707667` | oui |
| Arriérés sur `/metrics`, règles d'alerte | `4998afc` | `8707667` | oui |
| Commande `erase_deleted_account_shops` (caractérisation) | `4998afc` | aucun code de production | sans objet |

Preuve d'échec initiale présente et cohérente : **non** dans le handoff (voir M3). Rouge rejoué par la QA sur `4998afc` : `test_backlog_metrics.py` et `test_account_purge_resume.py` échouent à la collecte (`apps.core.backlog_metrics` absent) ; `test_erase_command.py` : 1 échec (collision de clé primaire dans le test lui-même), 28 réussis.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests des trois fichiers de la tâche | `pytest` | 42 réussis |
| Suite et couverture | `pytest apps/core apps/listings apps/shops apps/accounts --cov` | 4 757 réussis, 2 ignorés (préexistants), 0 échec ; couverture 98,35 %, `backlog_metrics.py` 100 %. Autres apps non relancées |
| Lint / format | `ruff check .`, `ruff format --check .` | sans erreur |
| Typage | `mypy .` | sans erreur |
| Sécurité | `bandit -q -r apps config` | sans erreur (avertissements `nosec` préexistants). `pip-audit` non lancé (réseau) |
| Migrations | `makemigrations --check --dry-run` | rien en attente |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique ; schemathesis non lancé (contrat inchangé) |
| Règles Prometheus | `promtool check rules` | **non lancé** : ni `promtool` ni image locale ; relecture manuelle et test YAML seulement |

### Vérifications ciblées
- **Reprise et concurrence** : deux `resume_account_purges`, `purge_user_media` et `cleanup_unused_media` en parallèle (4 fils, 25 médias, S3 simulé) : aucune erreur, 0 média restant, 0 objet restant, média du compte vivant intact. La suppression d'un compte est irréversible et le sélecteur ne voit que les suppressions validées.
- **Accès à `/metrics`** : refus avant toute requête SQL (test présent, mutation tuée).
- **Format** : page relue avec l'analyseur de `prometheus_client`, en mode simple et multiprocess : valide, aucune famille en double.
- **Volume** (100 000 médias, 100 000 événements outbox, 100 000 `FailedEvent`) : outbox 9 ms (16 ms si tout est en attente), index partiel `outbox_pending_idx` utilisé à l'état normal ; `FailedEvent` < 1 ms, index `failedevent_status_idx` ; médias 58 à 75 ms avec parcours séquentiel de `listings_media`. Acceptable à cette taille.
- **Données personnelles** : des nombres seulement ; journaux sans clé, identifiant de média ni message d'exception.

### Mutations (sur une copie dans le scratchpad, worktree non modifié)
| Mutation | Détectée |
|----------|----------|
| Commande : filtre anonymisé retiré ; `OU` suspendue, fermée, inactif ; `values_list("pk","pk")` ; jointure sur la clé de la vitrine | oui (2 à 16 échecs) |
| Commande : `OU owner__is_staff` ; `OU numéro non vérifié` | **non** (m1) |
| Reprise : sélecteur sans filtre anonymisé ; échec non isolé ; âge pris sur le média ; journal supprimé | oui |
| Reprise : remise derrière les autres retirée (`updated_at`) | **non** (M1) |
| Reprise : garde de `purge_account_media` retirée ; planification mensuelle | **non** (m2, m3) |
| Mesures : calculées avant le contrôle d'accès ; tous les `FailedEvent` ; source en panne non isolée ; absentes en multiprocess | oui |
| Règles : `MesuresIndisponibles` supprimée ; `for: 30d` | **non** (m4) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Reprise périodique, compte vivant jamais touché, rejouable, par lots, échecs isolés | `test_account_purge_resume.py` (6 tests) | oui, sauf l'absence de famine (M1) |
| Médias non purgés : nombre et âge | `test_the_metrics_count_what_is_left_and_its_age` | oui |
| Outbox en attente et `FailedEvent` définitifs | `test_backlog_metrics.py` | oui |
| Seuils et destinataire documentés | handoff §3, `alerts.yml`, `test_the_alert_rules_...` | oui |
| Aucune donnée personnelle | `test_pending_events_...`, `test_a_failure_does_not_stop_the_others` | oui |
| Réserve n1 : vitrines suspendues ou fermées de comptes vivants, identifiants distincts | `test_erase_command.py` | oui |

## 4. Problèmes

### [MAJEUR] M1 La protection contre la famine n'est vérifiée par aucun test
- **Où :** `backend/apps/listings/cleanup_services.py:108-109` ; `backend/apps/listings/tests/test_account_purge_resume.py:74-83`.
- **Observé :** remplacer `Media.objects.filter(pk=media_id).update(updated_at=timezone.now())` par `pass` laisse verts les 42 tests de la tâche et les 90 tests `-k "cleanup or purge"` de `listings`. `test_failing_media_do_not_starve_the_others` réussit parce que le premier passage écrit déjà `updated_at` par la transition vers `deleted`.
- **Attendu :** un test qui échoue quand des médias déjà `deleted` et toujours en échec remplissent le lot à chaque passage. Le code actuel est correct.
- **Reproduire :** appliquer la mutation, puis `pytest apps/listings -k "cleanup or purge"`. Test à écrire : lot de 2, 2 médias en échec durable et 2 sains, passer les échecs au moins deux fois, exiger que les 2 sains finissent purgés.

### [MAJEUR] M2 Base muette ou verrouillée : `/metrics` entier devient trop lent pour être relevé
- **Où :** `backend/apps/core/backlog_metrics.py:56-66`, `backend/apps/core/metrics.py:53-56`.
- **Observé :** base acceptant la connexion TCP sans répondre : page rendue en **15,0 s** (trois sources, `connect_timeout` de 5 s chacune). Table `listings_media` sous `ACCESS EXCLUSIVE` pendant 20 s : page rendue en **20,1 s** (aucun `statement_timeout`). Le `scrape_timeout` par défaut de Prometheus est de 10 s : le relevé échoue en entier, métriques en mémoire comprises. Avant ce changement, la page ne faisait aucune requête. Une connexion refusée répond bien en 0,0 s.
- **Attendu :** la page reste relevable pendant une panne de la base (borne globale sous 10 s : `statement_timeout` court, arrêt à la première source en échec de connexion, ou valeurs mises en cache).
- **Effet :** `MesuresIndisponibles` finirait par se déclencher (`absent`), mais les autres métriques de l'API manqueraient pendant l'incident.
- **Reproduire :** `DATABASE_URL` pointant vers un port local qui écoute sans jamais répondre, puis appeler `metrics_view` et chronométrer.

### [MAJEUR] M3 Handoff sans preuve du rouge ni résultats du vert
- **Où :** `docs/handoffs/BE-021-e.md`.
- **Observé :** ni sortie de l'échec initial, ni nombre de tests, couverture ou résultats des contrôles. La définition de « terminé » et la règle QA les demandent. La correction d'un test dans le commit `feat` (`test_erase_command.py`, identifiant du compte voisin fixé à 900 000) n'est pas signalée.
- **Attendu :** les deux preuves dans le handoff. Non bloquant ici : l'ordre des commits est respecté, le rouge a été rejoué (§1) et la correction du test est légitime (collision de clé primaire, assertions inchangées).
- **Reproduire :** `git show 8707667 -- backend/apps/shops/tests`.

### [MINEUR] m1 Deux angles de la réserve n1 restent non testés
- **Où :** `backend/apps/shops/tests/test_erase_command.py:201-213`.
- **Observé :** élargir `shops_left_to_erase` à `owner__is_staff=True` ou à un numéro non vérifié laisse les tests verts. La réserve n1 citait ces deux cas ; la fiche BE-021-e ne demandait que suspendue et fermée. Code correct.
- **Attendu :** paramétrer le test avec un propriétaire `is_staff` et un propriétaire sans `phone_verified_at`.

### [MINEUR] m2 Garde de `purge_account_media` non testée
- **Où :** `backend/apps/listings/services.py:270-276`.
- **Observé :** `if False:` à la place du contrôle : tests verts (le sélecteur filtre déjà le lot).
- **Attendu :** un appel direct sur le média d'un compte vivant, qui doit rendre `False` sans rien effacer.

### [MINEUR] m3 Fréquence de la reprise non testée
- **Où :** `test_the_resume_is_scheduled` ne vérifie que le nom de la tâche ; une planification mensuelle passe.

### [MINEUR] m4 Test des règles incomplet
- **Où :** `backend/apps/core/tests/test_backlog_metrics.py:89-99`.
- **Observé :** supprimer `MesuresIndisponibles` ou porter son `for` à 30 jours ne fait rien échouer, alors que le handoff la présente comme indispensable.

### [MINEUR] m5 Une source en panne « résout » les alertes en cours
- **Où :** `backend/apps/core/backlog_metrics.py:59-66`, `backend/observability/alerts.yml` (raisonnement, non exécuté faute de Prometheus).
- **Observé :** les séries d'une source en échec disparaissent ; une alerte déjà déclenchée sur elles passe à « résolue » avant que `MesuresIndisponibles` (5 min) ne se déclenche.
- **Attendu :** au minimum le noter dans la marche à suivre ; `keep_firing_for` peut l'éviter.

### [MINEUR] m6 Stockage qui ne répond plus : passages longs qui peuvent se chevaucher
- **Où :** `backend/apps/listings/cleanup_services.py:100-112` (analyse, non mesuré).
- **Observé :** jusqu'à 500 médias par passage, chacun attendant les délais S3 (3 essais, 3 s de connexion, 10 s de lecture), sans budget de temps ni verrou d'exécution unique, sur la file `default`. Avec plus d'une centaine de médias en attente, un passage peut dépasser l'heure et le suivant démarrer par-dessus.
- **Attendu :** arrêt du passage après N échecs consécutifs ou budget de temps (vaut aussi pour le nettoyage de BE-021-d).

## Contrôles sans constat
- Honnêteté sur le déploiement : le handoff §5 dit clairement qu'aucune alerte ne part sans Prometheus et Alertmanager, et que les règles n'ont pas été chargées dans un vrai Prometheus.
- Expressions de `alerts.yml` : syntaxe PromQL correcte à la relecture ; `absent(...) or ... == 0` couvre la disparition des mesures.
- Les événements publiés mais jamais consommés ne sont pas couverts par « en attente » ; le critère ne porte que sur les événements non publiés.

## 5. Tâches de suivi proposées
- Borner le temps de `/metrics` quand la base ne répond pas (M2).
- Compléter les tests : famine (M1), m1 à m4.
- Compléter le handoff (M3).
- Au déploiement : `promtool check rules`, puis un essai réel d'envoi d'alerte.
- Budget de temps pour les passages de purge (m6).

## Validation finale – 2026-12-30
**Commit examiné :** `43c1d7d` (diff `b8a081f..HEAD`) · **VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (nouveau)

- **M1, m1 à m6 soldés** : les mutants qui survivaient sont tués (remise derrière les autres, `is_staff`, numéro non vérifié, garde de `purge_account_media`, planification, règle `MesuresIndisponibles` supprimée ou `for: 30d`), ainsi que : échec non isolé, `statement_timeout` retiré, arrêt à la première panne retiré, échéance retirée, `keep_firing_for` retiré.
- **M2 soldé**, mesures rejouées : base muette **5,0 s** (15,0 s avant) ; table verrouillée 20 s : **2,3 s** (`listings_media`), 2,0 s (`core_outboxevent`, `core_failedevent`) (20,1 s avant) ; connexion refusée et multiprocess inchangés. **Aucune fuite du délai** : sur la même connexion en autocommit, `statement_timeout` reste à 0 après une lecture réussie ou interrompue, et une requête de 3 s passe.
- **M3 soldé** : preuves au handoff §6 (rouge décrit, non reproduit mot pour mot).
- **Contrôles** : `apps/listings`, métriques et commande d'effacement : 921 réussis ; ruff, format, mypy, migrations sans erreur ; schéma OpenAPI identique ; concurrence reprise, purge d'origine et nettoyage BE-021-d rejouée après fusion : aucune erreur, rien ne reste, compte vivant intact.
- **[MINEUR] m7** : remplacer `set_config(..., true)` par `false` (délai posé sur toute la connexion) laisse les tests verts. Code correct ; ajouter un test qui lit `statement_timeout` après un relevé (`backend/apps/core/backlog_metrics.py`, `_read`).
- **Limites** : une connexion déjà ouverte qui se tait en pleine requête reste non bornée (noté au handoff) ; `keep_firing_for` exige Prometheus 2.42 ou plus ; `promtool` toujours non lancé ; suite complète non relancée par la QA (en cours chez le développeur sur les bases 1 à 3, résultat non vu).
