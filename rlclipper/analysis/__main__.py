"""CLI de débogage : python -m rlclipper.analysis <replay> [--player PSEUDO] [--scoring FICHIER]

Affiche la frise du match (buts, démos) et les moments notés du joueur suivi, en texte.
Point d'entrée seulement : le paquet `analysis` n'importe pas `scoring` (sens des dépendances).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rlclipper.analysis.models import MatchData
from rlclipper.analysis.parsers.subtr_actor import SubtrActorParser, mark_tracked
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.config.settings import load_scoring
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.scoring.detect import detect
from rlclipper.scoring.models import Moment
from rlclipper.scoring.score import compile_scoring, score_all
from rlclipper.scoring.select import mark_selected, merge_overlaps, select
from rlclipper.storage.workspace import Workspace, default_root


def clock(t: float) -> str:
    """Temps de replay en m:ss.s."""
    m, s = divmod(max(t, 0.0), 60)
    return f"{int(m)}:{s:04.1f}"


def render_report(match: MatchData, moments: list[Moment], replay_name: str) -> str:
    names = {p.id: p.name for p in match.players}
    tracked = next((p for p in match.players if p.is_tracked), None)
    lines = [
        f"Replay : {replay_name} · {match.arena} · {clock(match.duration_s)} · "
        f"{match.frame_count} frames ({match.fps:.1f} i/s) · {match.parser}",
    ]
    for team in (0, 1):
        players = [p.name + (" *" if p.is_tracked else "") for p in match.players if p.team == team]
        lines.append(f"Équipe {team} : {', '.join(players)}")
    lines += ["", "Frise :"]
    events: list[tuple[float, str]] = []
    for g in match.goals:
        assist = f", passe {names.get(g.assister_id, '?')}" if g.assister_id else ""
        extra = " · prolongation" if g.overtime else ""
        events.append(
            (
                g.t,
                f"BUT   {g.score_after[0]}-{g.score_after[1]}  {names.get(g.scorer_id, '?')}"
                f"{assist} · {g.speed_kmh:.0f} km/h{extra}",
            )
        )
    for d in match.demos:
        events.append(
            (d.t, f"DÉMO  {names.get(d.attacker_id, '?')} → {names.get(d.victim_id, '?')}")
        )
    lines += [f"  {clock(t):>7}  {text}" for t, text in sorted(events)] or ["  (rien)"]
    who = tracked.name if tracked else "?"
    lines += ["", f"Moments de {who} ({len(moments)}, ★ = retenu) :"]
    for m in moments:
        mark = "★" if m.selected else " "
        lines.append(
            f"  {mark} {m.id} {m.score:>3}  {clock(m.t_start)}–{clock(m.t_end)}  "
            f"{m.label}  [{', '.join(m.reasons)}]"
        )
    if not moments:
        lines.append("  (aucun)")
    return "\n".join(lines)


def analyse(replay: Path, player: str, scoring: Path | None) -> str:
    ws = Workspace(default_root()).ensure()
    match = mark_tracked(SubtrActorParser(ws.cache).parse(replay), player)
    tracked_id = next(p.id for p in match.players if p.is_tracked)
    ball = BallTrack.load(Path(match.ball_track))
    cars = PlayerTracks.load(Path(match.players_track))
    rules = load_scoring(scoring)
    moments = score_all(detect(match, ball, cars, tracked_id), compile_scoring(rules))
    try:
        chosen = select(moments, rules.selection, match.duration_s)
    except ClipperError as e:
        if e.code is not ErrorCode.NO_MOMENTS:
            raise
        chosen = []
    return render_report(match, mark_selected(merge_overlaps(moments), chosen), replay.name)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m rlclipper.analysis", description=__doc__)
    ap.add_argument("replay", type=Path)
    ap.add_argument("--player", required=True, help="pseudo du joueur suivi")
    ap.add_argument("--scoring", type=Path, default=None, help="barème (défaut : celui fourni)")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # console Windows en cp1252 : ★, →, accents
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(analyse(args.replay, args.player, args.scoring))
    except ClipperError as e:
        print(f"{e.code} : {e.message}" + (f"\n{e.hint}" if e.hint else ""), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
