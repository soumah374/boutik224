# Rapport QA BE-014-d – backend (quatrième revue)

**Date :** 2026-12-26
**Commit examiné :** db73a66 (branche `fix/BE-014-d-masquage-logs`, `origin/main` 6358045 intégré ; comparé à `main` et à a395b0a)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 4

Un seul point bloque, et son correctif est court (B3). Les revues précédentes sont dans l'historique git de ce fichier.

**Décision du responsable du projet (2026-12-25), transmise par l'agent coordinateur :** en cas de doute, on masque, même si un prix collé à un numéro est abîmé. Les anciens B1, n1 et M2 sont des limites acceptées. B2 est corrigé.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Aucun chiffre d'un numéro ne reste | 84c3de9, 922d68d | 99c471d | oui |

Preuve rouge rejouée : 25 échecs à 922d68d (1847 réussis), comme annoncé. Les « 2 échecs » du « +224 » ne se rejouent pas depuis les commits (l'implémentation intermédiaire n'est pas commitée).

Tests modifiés : le retrait de l'espace simple avant un prix, « 622 61 23 45 200 OK » et « 622-612-345 150 000 » découlent de la décision. « both shown as masked » accepte maintenant un seul masque, sans perte de garantie. Aucun ne cache le défaut B3, qui n'était couvert par aucun test.

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests, `--create-db`, une suite à la fois | `apps/core`, `shops`, `listings`, `accounts` | 2573, 452, 786, 717 réussis (4528) |
| Lint, format, typage, bandit, migrations | `ci_checks.sh` | OK (`makemigrations --check` compris) |
| Couverture, audit, schéma OpenAPI | non rejoués | — |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| Aucune fuite absente de `main` | 2 séries de 20 000 textes par fonction, 1 à 3 numéros | **non** dans les logs, séparateur « + » (B3) ; oui sans « + » |
| Textes publiés : aucune fuite nouvelle | mêmes tirages | oui |
| Six textes de B2 et M1 | tests et rejeu | oui |
| Invariant « vraisemblable et reconnu : masqué en entier » | mêmes tirages | oui pour motif et publié, hors limites déclarées ; voir m1 |
| Coût | chaînes hostiles 4 000 puis 16 000, puis 64 000 caractères | oui, 0,3 s au plus pour 64 000 |
| Idempotence | mêmes tirages | oui |
| Données techniques dans les logs (UUID, empreintes, IP, dates, durées, lignes d'accès) | 3 000 tirages par type | identiques à `main` |
| Mutations de `_settled` et `_is_plausible` | 18 manuelles, sur copie | 10 détectées, 8 survivent (M1) |

## 4. Problèmes

### [BLOQUANT] B3 – Logs : un numéro écrit avec des « + » n'est plus masqué
- **Où :** `backend/apps/core/log_filters.py:182` (liste des formes) et `:63` (`_GAP`).
- **Observé :** `_PHONE_LOCAL` a été supprimé. C'était la seule forme locale qui acceptait « + » comme séparateur ; `_GAP` ne le contient pas. C'est l'écriture d'une espace dans une chaîne de requête. Vérifié aussi à travers `RedactionFilter`.

| Entrée (logs) | `main` et a395b0a | db73a66 |
|---------------|-------------------|---------|
| `GET /search?q=622+12+34+56 HTTP/1.1` | `...q=[PHONE]...` | inchangé, numéro lisible |
| `phone=622+12+34+56` | `phone=[PHONE]` | inchangé |
| `622 12+34 56` | `[PHONE]` | inchangé |

- **Portée :** logs seulement ; motif et textes publiés masquent. Toutes les fuites nouvelles des logs sur mes tirages viennent de là (311 sur 20 000 avec « + » parmi les séparateurs ; 0 sur 20 000 sans).
- **Attendu :** masqué comme sur `main`, avec un test.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import redact_text as r; print(r(\"q=622+12+34+56\"))"'`
- **Correctif vérifié sur une copie :** remettre `_PHONE_LOCAL` parmi les formes de `_log_readings`. L'exemple est alors masqué et les 1875 tests de masquage passent.

### [MAJEUR] M1 – Tests : le cœur de la nouvelle règle est peu gardé
- **Observé :** 8 mutations sur 18 survivent : croisements ignorés (`sure += plausible`), croisement limité à la lecture suivante, lecture imbriquée comptée comme croisée, `s in kept` retiré (ligne 230), prix retirés de `within`, espaces non réunies et parenthèses non retirées dans `_is_plausible`, et le retour sur « ( » retiré de `_run_readings`.
- **Attendu :** un test par règle, en particulier les lectures qui se croisent.

### [MINEUR]
- **m1** Logs : après « chiffre. » ou un « + », un numéro reconnu seul reste lisible (`503.` suivi de `622.123.456`, `6+603075398`). Antérieur ; la limite déclarée ne cite que le numéro d'un bloc après « chiffre. ».
- **m2** Listes de prix sans aucun numéro : `Prix : 620 000 650 000 630 000` devient `Prix : 620 000 [PHONE] 000` en texte publié (`main` : intact). La décision ne vise que les prix collés à un numéro. Sur des listes artificielles séparées par des espaces : 28 % de textes touchés sur `main`, 36 % ici ; dans les logs, 0 % → 51 %. Avec des virgules ou des devises : aucun changement. À signaler au responsable.
- **m3** `%20` mêlé à d'autres séparateurs : une fuite nouvelle dans le motif sur 20 000 textes, écriture invraisemblable.
- **m4** Handoff : « aucune fuite que `main` n'avait pas » est contredit par B3 ; les tirages n'employaient manifestement pas « + ».

## 5. Tâches de suivi proposées
- Ajouter « + » aux écritures des tests de logs ; tests des croisements (M1).

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; couverture, audit et schéma ; schemathesis ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs.
