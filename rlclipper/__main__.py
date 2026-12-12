"""Point d'entrée : `python -m rlclipper` démarre le serveur local et ouvre le navigateur.

TODO(phase 3) : démarrer uvicorn avec rlclipper.server.app sur 127.0.0.1:<port>,
ouvrir http://localhost:<port> (cible : interface prête en moins de 3 s).
"""

import sys

from rlclipper import __version__


def main() -> None:
    print(f"RL Clipper {__version__} : agent pas encore implémenté (voir docs/ROADMAP.md).")
    print("Outil non officiel, non affilié à Psyonix ou Epic Games.")
    sys.exit(0)


if __name__ == "__main__":
    main()
