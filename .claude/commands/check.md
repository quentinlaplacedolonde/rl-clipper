---
description: Lance ruff, mypy et pytest puis résume
---

Lance, dans cet ordre, en t'arrêtant au premier échec pour l'analyser :

1. `uv run ruff check .`
2. `uv run ruff format --check .`
3. `uv run mypy rlclipper`
4. `uv run pytest`

Résume en français : ce qui passe, ce qui échoue (fichier:ligne), et la correction proposée. Ne corrige rien sans le dire. Ne lance jamais `pytest -m game`.
