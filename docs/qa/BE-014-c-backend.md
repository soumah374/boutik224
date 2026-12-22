# Rapport QA BE-014-c – backend

**Date :** 2026-12-22
**Commit examiné :** f920d14 (branche `fix/BE-014-c-masquage-numeros`, base 8008c8a)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Numéros collés, lisibilité, coût | 7d9e81e | 23bf06c | oui |
| Réservation libérée, plafond, tests manquants | 531e377 | 5e98864 | oui |

Preuve d'échec initiale rejouée et conforme : 29 failed / 37 passed, puis 4 failed / 14 passed.
Aucun test existant modifié ni assoupli (deux fichiers de tests ajoutés).

## 2. Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| Tests et couverture (CI de la PR #37, f920d14) | 2040 réussis, 1 avertissement, 98,37 % ; tous les contrôles CI verts |
| Avertissement | `RuntimeWarning` de `runpy` dans `test_metrics_multiprocess.py`, sans rapport avec la tâche |
| Tests ciblés locaux (`apps/accounts`, `apps/core`) | 1498 réussis |
| `ruff check`, `ruff format --check`, `mypy` (341 fichiers) | OK |
| Mutations manuelles (13) | 12 détectées, 1 survivante (n5) |

## 3. Couverture des critères
| Critère | Vérification | OK |
|---------|--------------|----|
| M1 : numéro collé à un point ou à un mot masqué (motif et logs) | tous les exemples de la revue BE-014-b rejoués ; l'admin affiche le motif enregistré | oui, hors chiffres non ASCII (n1) |
| Séparateurs refusés par l'application masqués dans le motif | rejoués | oui |
| Montant suivi d'une devise : seul cas en groupes de trois laissé visible | rejoué | oui |
| Logs lisibles (UUID, empreintes, dates, IPv4 avec port, montants) | 50 000 tirages par ligne | oui |
| Coût linéaire des règles de numéros | entrées de 20 000 et 160 000 caractères | oui (voir n6) |
| Réservation libérée après échec, jamais celle d'un autre | Redis réel | oui |
| Conservation de 1 à 120 mois | tests et mutation | oui |
| Tests manquants de BE-014-b | mutations détectées | oui |

**Taux annoncés** (avant → après), confirmés à la marge du tirage : listes d'entiers 0-999
8,4 % → 1,8 % ; 0-99999 et listes à tirets inchangées ; IPv4 avec port, UUID, empreintes : → 0 % ;
horodatages, montants avec devise, identifiants de 1 à 8 chiffres : 0 %. Une IPv4 en 60-69 **sans**
port reste masquée dans 7,5 % des cas (inchangé).

**Réservation (Redis réel, fils d'exécution) :**
- échec d'un membre après expiration de sa réservation et reprise par un collègue : la réservation
  et le code du collègue restent intacts ;
- échec du premier appel d'un membre après le succès de son second : réservation conservée ;
- 30 séries de 6 membres simultanés dont une moitié en échec : aucune incohérence (jamais deux
  succès, jamais de réservation orpheline).

## 4. Problèmes

### [MAJEUR] M1 – Logs : des numéros auparavant masqués deviennent visibles
- **Où :** `backend/apps/core/log_filters.py:73`.
- **Observé :** la règle qui distingue une liste d'un numéro laisse passer une écriture espacée
  courante selon ce qui la suit. Le handoff n'en déclare qu'un exemple. Détail hors rapport.
- **Attendu :** ne traiter comme liste qu'une suite qui en est clairement une, avec un test.
- **Portée :** logs seulement. Le motif tracé et la forme E.164 enregistrée par l'application restent
  masqués, d'où la gravité non bloquante.

### [MINEUR]
- **n1** Chiffres non ASCII, acceptés par `normalize_phone` : non masqués dans le motif ni dans les
  logs (limite déclarée, et antérieure à la tâche). Correction du rapport BE-014-b : mon contrôle
  d'alors concluait à tort qu'ils étaient masqués. Normaliser les chiffres avant le masquage.
- **n2** Un numéro collé à une longue suite hexadécimale n'est plus masqué dans les logs (il l'était ;
  cas peu vraisemblable, déclaré).
- **n3** Dans le motif, des nombres placés juste avant un numéro peuvent n'en faire masquer qu'une
  partie (antérieur à la tâche, même résultat avant).
- **n4** Les identifiants de neuf chiffres commençant par 6 et précédés de `_` sont maintenant tous
  masqués (déclaré en limite, mais contredit le critère « aucun taux n'augmente »).
- **n5** Aucun test ne vérifie la décision « montant avec devise : seulement en groupes de trois » :
  revenir à l'ancienne règle ne fait échouer aucun test (`log_filters.py:187`).
- **n6** Une autre règle de masquage, non modifiée ici, a un coût non linéaire sur certaines entrées
  longues (antérieur, coût identique avant et après). Détail hors rapport ; tâche de suivi.

Restent ouverts de BE-014-b : n3 (découpages des logs), n7, m5, m6.

## 5. Tâches de suivi proposées
- M1 et n5 : petit correctif sur `main` (la PR #37 a été fusionnée pendant la revue).
- n6 : borner la règle concernée ou la taille du texte masqué.
- n1 : normaliser les chiffres Unicode.

## Non vérifié
`make check` ; `mutmut` ; schemathesis (contrat inchangé) ; `bandit`, `pip-audit`, migrations et
schéma autrement que par la CI ; logs d'une application en fonctionnement réel.
