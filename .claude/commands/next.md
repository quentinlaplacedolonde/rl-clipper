---
description: Prend la prochaine tâche de la ROADMAP et la réalise
argument-hint: "[tâche précise, optionnel]"
---

1. Lis `docs/ROADMAP.md`. Si `$ARGUMENTS` est fourni, prends cette tâche ; sinon prends la première case `[ ]` qui n'est pas marquée 🎮 (les tâches 🎮 demandent le PC de l'utilisateur avec Rocket League : signale-la et passe à la suivante réalisable).
2. Vérifie que la phase précédente a atteint son critère de passage. Si la tâche dépend du spike et que `spike/RESULTS.md` n'est pas rempli, arrête-toi et dis-le.
3. Relis la section de `docs/03-specifications-techniques.md` qui la concerne. N'invente aucune API : si une info manque, ajoute-la aux « Questions ouvertes » de la ROADMAP et pose la question.
4. Propose un plan court (fichiers touchés, tests prévus), puis écris d'abord les tests, puis le code.
5. Lance `uv run ruff check . && uv run ruff format --check . && uv run mypy rlclipper && uv run pytest`.
6. Quand tout passe : coche la tâche dans `docs/ROADMAP.md`, note toute décision dans `docs/DECISIONS.md`, et fais un commit en français à l'impératif.
7. Résume en français : ce qui est fait, ce qui reste, et ce que l'utilisateur doit tester sur son PC le cas échéant.
