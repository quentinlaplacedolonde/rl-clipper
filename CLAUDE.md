# CLAUDE.md

@AGENTS.md

## Spécifique à Claude Code

- Commandes du projet (dans `.claude/commands/`) :
  - `/next` : prend la prochaine tâche de `docs/ROADMAP.md` et la réalise.
  - `/check` : lance ruff, mypy et pytest, puis résume.
  - `/spike` : guide le jalon 1 (Stats API + EAC), jour par jour.
  - `/spec <sujet>` : retrouve la section des specs qui concerne un sujet avant de coder.
- Commence chaque session en lisant `docs/ROADMAP.md` pour savoir où en est le projet.
- Pour une tâche de plus d'un fichier, propose d'abord un plan court (mode plan) avant d'écrire.
- Ne lance jamais `pytest -m game`, OBS, ni Rocket League toi-même : demande à l'utilisateur de le faire et de te coller le résultat.
- Réponds à l'utilisateur en français.
