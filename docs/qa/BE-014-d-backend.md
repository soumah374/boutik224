# Rapport QA BE-014-d – backend (cinquième revue)

**Date :** 2026-12-26
**Commit examiné :** 6967736 (branche `fix/BE-014-d-masquage-logs`, comparé à `origin/main` 6358045 et à db73a66)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 4

Un seul point bloque (B4), introduit par la correction de m2. Son correctif est court et a été essayé. Les revues précédentes sont dans l'historique git de ce fichier.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| « + », listes de prix, blancs, parenthèses | 655fccc | 4312f08 | oui |
| Séparateurs simples mêlés, 224 sans « + » | 1757908 | 6967736 | oui |

Preuve rouge rejouée : 5 puis 9 échecs, comme annoncé.

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests, `--create-db`, une suite à la fois | `apps/core`, `shops`, `listings`, `accounts` | 2609, 452, 786, 717 réussis (4564) |
| Lint, format, typage, bandit, migrations | `ci_checks.sh` | OK |
| Couverture, audit, schéma OpenAPI | non rejoués | — |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| B3 (« + ») et textes des revues précédentes | rejoués | oui |
| Textes publiés : aucune fuite absente de `main` | rejeu des tirages et cas ciblés sur les prix | **non** (B4) |
| Logs, motif : aucune fuite absente de `main` | idem | non, limite déclarée (M1) |
| Coût | chaînes hostiles jusqu'à 64 000 caractères | oui, 0,23 s au plus |
| Données techniques dans les logs et le motif | 10 types, 3 000 tirages chacun | identiques à `main` et à db73a66 |
| Idempotence | 20 000 textes | oui |
| Mutations | 17 manuelles, sur copie | 15 détectées (m1) |

## 4. Problèmes

### [BLOQUANT] B4 – Texte publié : un numéro entier est publié après une liste de prix
- **Où :** `backend/apps/core/log_filters.py:363-364` (`in_price`, avec `_has_round_thousands` ligne 321).
- **Observé :** une lecture classée prix par `in_price` devient à son tour un prix pour la suivante. La chaîne traverse virgule, tiret et saut de ligne et atteint un numéro en « 6XX 000 XXX ». Le numéro est enregistré et publié en entier. `main` et db73a66 le masquaient.

| Entrée (texte publié) | `main` | 6967736 |
|-----------------------|--------|---------|
| `Prix 600 000 650 000 622 000 123` | `Prix 600 000 650 000 [PHONE]` | inchangé |
| `Prix 600 000, 650 000`, saut de ligne, `622 000 123` | numéro masqué | inchangé |
| `Tarif : 650 000 - 600 000 - 664 000 000` | numéro masqué | inchangé |

- **Fréquence :** « Prix » suivi de deux montants puis d'un numéro « 6XX 000 XXX » : numéro entier publié dans 53 à 59 % des cas (500 tirages par combinaison de séparateurs, douze combinaisons), 0 % sur `main` et db73a66. Vérifié aussi à travers `clean_public_paragraphs`.
- **Portée :** cas étroit (numéro contenant « 000 », deux montants sans devise avant lui), mais fuite complète, publique, contraire à « en cas de doute, on masque » et absente des limites déclarées.
- **Attendu :** le numéro est masqué.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import mask_phone_numbers as m; print(m(\"Prix 600 000 650 000 622 000 123\"))"'`
- **Correctif essayé sur une copie :** ne pas chaîner, c'est-à-dire ne comparer qu'à la fin du dernier prix reconnu par `_is_price_or_size`. Les exemples sont alors masqués, `Prix : 620 000 650 000 630 000` reste intact et les 1911 tests de masquage passent. Ajouter un test.

### [MAJEUR] M1 – Logs et motif : fuites absentes de `main` (limite déclarée, non encore acceptée)
- **Observé :** il faut les deux conditions : un « 6XX XXX » juste avant le numéro, sans ponctuation (`Stand 650 000 `), et un numéro dont un séparateur diffère des autres. `Stand 650 000 622 - 12 34 56` donne `Stand [PHONE] - 12 34 56` (`main` : `Stand 650 000 [PHONE]`). Dans ces conditions, 50 à 68 % des tirages laissent une fuite nouvelle. Avec un autre contexte avant, ou un séparateur unique : aucune sur mes 6 000 tirages par série.
- Aussi vrai avec « / » (`622 / 12 34 56`), que le handoff ne cite pas : il ne parle que de virgule et de tiret.
- La docstring de `mask_free_text` promet de masquer « quels que soient les caractères autour et entre eux » : ce n'est plus exact dans ce cas.
- **Gravité retenue : majeure, non bloquante.** L'écriture et le contexte sont tous deux inhabituels, le résultat reste dans les logs et le motif d'administration, et le total des fuites baisse nettement par rapport à `main`. C'est une appréciation : si le responsable exige « aucune fuite nouvelle », ce point devient bloquant.
- **Attendu :** décision du responsable ; sinon, ne plus écarter la lecture invraisemblable dans ce cas, au prix de montants entamés.

### [MINEUR]
- **m1** Mutations survivantes : la condition « tous les groupes de trois » de `_has_round_thousands`, et la condition « commence dans le prix précédent » de `in_price`.
- **m2** Handoff : compléter la limite de M1 avec « / » et déclarer l'effet de la règle des « 000 ».
- **m3** `%20` mêlé à d'autres séparateurs : 2 fuites nouvelles dans les logs et 1 dans le motif sur 20 000 textes, écriture invraisemblable.
- **m4** Logs : listes de prix sans numéro pouvant être masquées (limite déclarée, à porter à la connaissance du responsable).

## 5. Tâches de suivi proposées
- Test d'un numéro « 6XX 000 XXX » après des listes de prix de longueurs variées (B4).

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; couverture, audit et schéma ; schemathesis ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs.
