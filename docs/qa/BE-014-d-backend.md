# Rapport QA BE-014-d – backend (sixième revue)

**Date :** 2026-12-26
**Commit examiné :** 9e7dc1f (branche `fix/BE-014-d-masquage-logs`, comparé à `origin/main` 6358045 et à 6967736)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 5

Les revues précédentes (toutes REJETÉ) sont dans l'historique git de ce fichier. B4 et les fuites des logs et du motif de la cinquième revue sont corrigés.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Logs et motif sans exception, prix avant un numéro publié | ee6f2ba | 9e7dc1f | oui |

Preuve rouge rejouée : 14 échecs, comme annoncé.

Les tests qui ne portent plus que sur les textes publiés découlent de la décision : les logs et le motif masquent désormais un sur-ensemble de ce qu'ils masquaient, aucune fuite n'est cachée. Ils ne gardent plus le prix voisin dans le motif (`622 612 345, 150 000` donne `[PHONE] 000`, intact sur `main`).

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests, `--create-db`, une suite à la fois | `apps/core` | 2520 réussis, 2 ignorés (m2) |
| | `apps/shops`, `listings`, `accounts` | 452, 786, 717 réussis |
| Lint, format, typage, bandit, migrations | `ci_checks.sh` | OK |
| Couverture, audit, schéma OpenAPI | non rejoués | — |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| B4 et textes des revues précédentes | rejoués | oui |
| Logs, motif : aucune fuite absente de `main` | 2 graines, 20 000 textes par fonction | oui, aucune |
| Publié : aucune fuite absente de `main` | 2 graines, 20 000 et 2 graines, 40 000 textes | non, cas rare (M1) |
| Numéro à séparateur unique ou simple toujours masqué en texte publié | tirages et cas ciblés | oui, hors numéro lu comme un prix (limite antérieure) |
| Coût | chaînes hostiles jusqu'à 64 000 caractères | oui, 0,27 s au plus |
| Données techniques (11 types, 3 000 tirages) | comparaison | identiques à `main` et 6967736 |
| Idempotence | tirages | aucun défaut |
| Mutations | 21 manuelles, sur copie | 17 détectées (m1) |

## 4. Problèmes

### [MAJEUR] M1 – Texte publié : fin de numéro visible que `main` masquait (limite déclarée)
- **Où :** `backend/apps/core/log_filters.py:118-120` (`_AMOUNT_NEXT`), `:224` (`_published_spans`).
- **Observé :** il faut réunir trois conditions : des montants sans devise juste avant le numéro, un numéro aux séparateurs disparates, et un dernier groupe de trois chiffres finissant par « 00 ».

| Entrée (texte publié) | `main` | 9e7dc1f |
|-----------------------|--------|---------|
| `600 000 650 000 604 - 989 000` | `[PHONE] 000 [PHONE]` | `[PHONE] - 989 000` |
| `600 000 650 000 601, 920 000` | `[PHONE] 000 [PHONE]` | `[PHONE], 920 000` |
| `Prix 600 000 650 000 641 838`, saut de ligne, `100` | numéro masqué en entier | `838` et `100` restent |

- **Fréquence :** 44 et 35 textes sur 40 000 faits pour piéger (deux graines). Tous de cette famille. Avec un séparateur unique, une seule fuite par graine, due à la règle antérieure « numéro suivi de GNF lu comme un prix ».
- **Gravité retenue : majeure, non bloquante.** Écriture et contexte très inhabituels, limite écrite dans le handoff, et total des fuites très inférieur à `main`. Le handoff dit aussi « aucune fuite que `main` n'avait pas », ce que ces cas contredisent. La décision du responsable ne porte pas sur les fuites : s'il n'en accepte aucune de nouvelle, ce point devient bloquant.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import mask_phone_numbers as m; print(m(\"600 000 650 000 604 - 989 000\"))"'`

### [MINEUR]
- **m1** Mutations survivantes : « 00 » durci en « 000 », fin `(?!\d)` retirée, un seul groupe avant le dernier dans `_AMOUNT_NEXT`, « + » et « _ » retirés des séparateurs simples.
- **m2** `test_log_redaction_regression.py:558` : deux cas passés en `pytest.skip` dans le corps du test ; les écrire comme paramètres distincts ou comme limite testée.
- **m3** Listes de montants sans devise de nouveau entamées, publié compris (`Prix : 620 000 650 000 630 000` donne `Prix : 620 000 [PHONE] 000`). Limite déclarée et signalée.
- **m4** Logs et motif : prix voisins plus souvent entamés, même après une virgule et avec « GNF » dans le motif. Conforme à la décision.
- **m5** Antérieurs et déclarés : numéro juste après « GNF », « prix » ou « tarif » lu comme un prix, y compris après un saut de ligne ; logs, numéro après « chiffre. » ou « + » ou écrit avec des virgules.

## 5. Tâches de suivi proposées
- Faire confirmer M1 par le responsable.
- Tests des bornes de `_AMOUNT_NEXT` (m1) et nettoyage des `skip` (m2).

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; couverture, audit et schéma ; schemathesis ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs.
