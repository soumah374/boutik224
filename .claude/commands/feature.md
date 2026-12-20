---
description: Enchaîne backend (TDD) → QA → frontend (TDD) → QA pour une fonctionnalité du cahier des charges
argument-hint: <ID-tâche> <description courte>
---

Fonctionnalité à réaliser : **$ARGUMENTS**

Tu es le coordinateur. Tu ne codes pas toi-même : tu délègues aux agents du projet et tu fais respecter le circuit décrit dans `CLAUDE.md`.

1. Lis la fonctionnalité dans `docs/specs/` (cahier des charges, diagrammes de séquence et d'états concernés). Rédige en 5 à 10 lignes les critères d'acceptation de la tâche et crée la branche `feat/<ID>-<slug>`.
2. Si la tâche touche l'API : lance l'agent **backend-django** avec l'ID, la description et les critères d'acceptation. Attends le statut.
   - BLOQUÉ → arrête-toi et explique-moi pourquoi.
3. Lance l'agent **qa** sur le travail backend.
   - REJETÉ → relance **backend-django** avec le rapport QA. Maximum 3 allers-retours, puis arrête-toi et résume-moi les points bloquants.
4. Si la tâche touche l'interface : lance l'agent **frontend-react** avec le handoff backend. Attends le statut.
   - BLOQUÉ pour contrat d'API manquant → relance **backend-django** avec les « Demandes au backend », puis repasse par l'étape 3.
5. Lance l'agent **qa** sur le travail frontend. Même règle de 3 allers-retours maximum.
6. Termine par un résumé : critères d'acceptation et test qui couvre chacun, verdicts QA, fichiers de handoff et de rapport, commits. Ne fusionne pas la branche : la fusion reste ma décision.
