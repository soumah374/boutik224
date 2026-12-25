# Rapport QA BE-014-d – backend (contre-revue)

**Date :** 2026-12-25
**Commit examiné :** 9a89be7 (branche `fix/BE-014-d-masquage-logs`, comparé à `origin/main` dbe345c)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 2 · MINEUR : 3

La première revue (0ba676d, REJETÉ, 2 BLOQUANT · 2 MAJEUR · 6 MINEUR) est dans l'historique git de ce fichier. B1, M1 et M2 sont corrigés ; B2 ne l'est qu'en partie.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Première livraison | 7823545, 56f902b | 67b7065 | oui |
| Suites de la première revue | 086f92c | cf08ac1 | oui |

Preuve rouge rejouée (tests actuels, filtre de 086f92c) : 184 échecs, 1477 réussis, comme annoncé pour les échecs. Les tests n'ont pas changé depuis 086f92c.

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests | `apps/core`, `apps/shops`, `apps/listings`, un par un | 2359 + 452 + 715 = 3526 réussis, comme annoncé |
| Tests | `apps/accounts` | 717 réussis |
| Lint, format, typage, bandit, migrations | `ci_checks.sh` | OK |
| Audit, schéma OpenAPI | non rejoués | dépendances et API inchangées depuis la première revue (OK alors) |
| Couverture | non remesurée | 98,63 % à la première revue |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| B1 : numéro précédé d'un nombre | scénarios rejoués, 60 000 tirages | oui, reste M1 |
| Aucune fuite absente de `main` | 60 000 tirages par fonction | **non** : 2 à 3 par fonction (M1, M2) |
| Aucun nouveau prix abîmé dans les textes publiés | tirages ciblés | **non** (B1) |
| Coût linéaire | chaînes hostiles, 4 000 puis 16 000 caractères ; texte de 100 000 | oui, aucun cas quadratique trouvé ; n1 de la première revue corrigé |
| Idempotence | tirages | aucun cas nouveau |
| Mutations | 20 mutations manuelles sur copie | 20 détectées |

Sur mes tirages, la branche laisse bien moins de fuites que `main` (textes avec au moins un chiffre de numéro visible, `main` → branche) : logs 8835 → 6455, motif 5164 → 4079, publié 5800 → 4031. Mes textes contiennent des écritures volontairement hostiles (numéros collés) ; ces totaux ne mesurent pas un taux réel.

## 4. Problèmes

### [BLOQUANT] B1 – Textes publiés et motif : le prix après un numéro en groupes de trois est encore détruit
- **Où :** `backend/apps/core/log_filters.py:277-293` (`_widest_end`) et `:116-117` (`_AMOUNT_WITH_CURRENCY`).
- **Observé :** l'extension ne s'arrête que devant un montant suivi d'une devise reconnue et écrit avec des espaces ou des points. Un numéro « 6XX XXX XXX » ou « 6XX.XXX.XXX » n'est pas « habituel » : s'il contient un autre groupe commençant par 6, le prix sans devise, en « F » ou écrit « 150,000 » est avalé, même après une virgule, un point ou un saut de ligne. Le texte est enregistré ainsi.

| Entrée (texte publié) | `main` | Branche |
|-----------------------|--------|---------|
| `Appelez le 622 612 345, 150 000` | `Appelez le [PHONE], 150 000` | `Appelez le [PHONE] 000` |
| `622 612 345, 150 000 F` | `[PHONE], 150 000 F` | `[PHONE] 000 F` |
| `622 612 345, 150,000 GNF` | `[PHONE], 150,000 GNF` | `[PHONE],000 GNF` |
| `622.123.664 - 250 000 la paire` | `[PHONE] - 250 000 la paire` | `[PHONE] la paire` |
| `Contact 622 612 345`, saut de ligne, `150 000 la paire` | prix intact | `Contact [PHONE] 000 la paire` |

- **Fréquence :** 1 000 numéros « 6XX XXX XXX » tirés au hasard par cas, `mask_phone_numbers` et `mask_free_text` : prix « 150 000 » ou « 150 000 F » abîmé dans 17 à 20 % des cas, « 150,000 GNF » dans 8 à 12 %, quel que soit le séparateur. `main` : 0 %.
- **Attendu :** prix intact comme sur `main`. Un prix sans devise est courant.
- **Piste, non vérifiée :** ne pas étendre quand le séparateur qui suit la première lecture diffère de ceux qu'elle contient (« , », « . », saut de ligne, « - »). Le cas séparé par une simple espace resterait ambigu et pourrait être déclaré en limite.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import mask_phone_numbers as m; print(m(\"Appelez le 622 612 345, 150 000\"))"'`
- Si le propriétaire du produit accepte ce cas comme limite déclarée, ce point cesse d'être bloquant. Le handoff ne le déclare aujourd'hui que pour les logs.

### [MAJEUR] M1 – Logs : un second numéro reste en partie visible, alors que `main` le masquait
- **Où :** `log_filters.py:48` (`_START_LOCAL`, nouvelle branche après « chiffre. ») et `:203` (rien n'est cherché à l'intérieur d'une lecture jugée sûre).
- **Observé :** `620.013.607 66 89 00 831` donne `[PHONE] 831` (`main` : `[PHONE] [PHONE]`) ; `620.013.607 62 21 23 456` donne `[PHONE] 456`. « 607 66 89 00 », à cheval sur les deux numéros, est pris pour une écriture habituelle.
- **Attendu :** les deux numéros masqués.

### [MAJEUR] M2 – Texte publié : deux numéros suivis d'un prix, le second reste en partie visible
- **Où :** `log_filters.py:288`.
- **Observé :** `650 620 488 668 773 321 650 000 000 GNF` donne `[PHONE] 773 321 650 000 000 GNF` (`main` : `[PHONE] [PHONE] 650 000 000 GNF`). « 773 321 650 000 000 GNF » est lu comme un seul montant et arrête l'extension. Même chose avec `...321.650 000 000 FG`.
- **Attendu :** les deux numéros masqués, le prix intact. Demande deux numéros en groupes de trois sans ponctuation entre eux, d'où la gravité.

### [MINEUR]
- **n1** Logs et motif : début de prix masqué après un numéro, même avec « GNF » (`622 656 748 150 000 GNF` donne `[PHONE] 000 GNF` ; 9 à 10 % des numéros en groupes de trois dans le motif). Déclaré en limite pour les logs, pas pour le motif.
- **n2** `611 22 33 62 21 23 456` laisse « 21 23 456 » visible dans les trois fonctions. Antérieur.
- **n3** Handoff : « aucune fuite que `main` n'avait pas » et « aucun nouveau prix abîmé » sont contredits par B1, M1 et M2. Les tirages annoncés ne couvraient vraisemblablement que des prix avec devise reconnue ; les tests aussi (`PRICES` dans `test_log_redaction_regression.py`).

## 5. Tâches de suivi proposées
- Tests et tirages avec des prix sans devise, en « F » et avec virgule de milliers ; deux numéros consécutifs suivis d'un prix.

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; couverture, audit et schéma sur ce commit ; schemathesis ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs ; chiffres d'écritures autres que les quatre testées.
