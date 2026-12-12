"""Accès SQLite (rlclipper.db) et application des migrations numérotées.

Specs : schéma SQLite dans « Modèles de données ». Les migrations sont les fichiers
`migrations/NNN_nom.sql`, appliquées dans l'ordre ; la version courante est `PRAGMA user_version`.
SQLite ne garde que l'index (replays, jobs, états) : les données des étapes sont en JSON.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_MIGRATION = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


def migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    """Migrations triées par numéro ; un trou ou un doublon de numéro est une erreur."""
    found = sorted(
        (int(m.group(1)), p) for p in directory.iterdir() if (m := _MIGRATION.match(p.name))
    )
    numbers = [n for n, _ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        raise RuntimeError(f"migrations mal numérotées : {numbers}")
    return found


def schema_version(con: sqlite3.Connection) -> int:
    return int(con.execute("PRAGMA user_version").fetchone()[0])


def migrate(con: sqlite3.Connection, directory: Path = MIGRATIONS_DIR) -> int:
    """Applique les migrations manquantes, chacune dans sa transaction. Renvoie la version."""
    current = schema_version(con)
    for number, path in migrations(directory):
        if number <= current:
            continue
        script = path.read_text("utf-8")
        # executescript valide la transaction en cours : on l'ouvre et la ferme nous-mêmes.
        try:
            con.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
        except sqlite3.Error:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        current = number
    return current


def connect(path: Path) -> sqlite3.Connection:
    """Ouvre la base (créée si besoin), active les clés étrangères et migre."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    migrate(con)
    return con
