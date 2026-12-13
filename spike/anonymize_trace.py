"""Anonymise une trace du spike avant de la copier dans tests/fixtures/statsapi_traces/.

Le dépôt est public : les pseudos, identifiants de compte, noms de fichiers et chemins locaux
sont remplacés de façon cohérente dans le fichier (même joueur = même remplaçant). Seules les
lignes `in` et `out` sont gardées ; `Data` reste une chaîne JSON si elle l'était.

Usage :
    uv run python spike/anonymize_trace.py spike/traces/X.jsonl \
        tests/fixtures/statsapi_traces/nom.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

NAME_KEYS = {"Name", "PlayerName"}
REPLACED: dict[str, str] = {
    "PrimaryId": "Epic|anon{n}|0",
    "FileName": "replay{n}",
    "MatchGuid": "{n:032X}",
    "Path": "C:/replays/replay{n}.replay",
}


class Anonymizer:
    def __init__(self) -> None:
        self.maps: dict[str, dict[str, str]] = {}

    def _sub(self, kind: str, value: str, pattern: str) -> str:
        if not value:
            return value
        table = self.maps.setdefault(kind, {})
        if value not in table:
            table[value] = pattern.format(n=len(table) + 1)
        return table[value]

    def walk(self, obj: Any, parent: str = "") -> Any:
        if isinstance(obj, dict):
            out: dict[str, Any] = {}
            for key, value in obj.items():
                if isinstance(value, str) and key in NAME_KEYS:
                    kind = "team" if parent == "Teams" else "player"
                    pattern = "Equipe{n}" if kind == "team" else "Joueur{n}"
                    out[key] = self._sub(kind, value, pattern)
                elif isinstance(value, str) and key in REPLACED:
                    out[key] = self._sub(key, value, REPLACED[key])
                else:
                    out[key] = self.walk(value, key)
            return out
        if isinstance(obj, list):
            return [self.walk(item, parent) for item in obj]
        return obj

    def message(self, msg: dict[str, Any]) -> dict[str, Any]:
        data = msg.get("Data")
        if isinstance(data, str):
            try:
                decoded = json.loads(data)
            except json.JSONDecodeError:
                return self.walk(msg)  # type: ignore[no-any-return]
            return {**self.walk(msg), "Data": json.dumps(self.walk(decoded), ensure_ascii=False)}
        return self.walk(msg)  # type: ignore[no-any-return]


def anonymize(src: Path, dst: Path) -> int:
    anon = Anonymizer()
    lines: list[str] = []
    for line in src.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("dir") not in ("in", "out") or not isinstance(rec.get("msg"), dict):
            continue
        rec["msg"] = anon.message(rec["msg"])
        lines.append(json.dumps(rec, ensure_ascii=False))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(lines) + "\n", "utf-8")
    return len(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    args = ap.parse_args()
    print(f"{anonymize(args.src, args.dst)} lignes -> {args.dst}")


if __name__ == "__main__":
    main()
