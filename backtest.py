"""
backtest.py
Checks whether the My Team verdicts would have been useful earlier this season.
Not part of the normal run. Needs data/match_history.json (from fetch_fpl.py).

For each past gameweek and each window (4, 6, 8 matches) every regular gets a verdict
using only matches and prices known at the next deadline. We then compare average points
over their next 5 matches with the same peers' average (or a price trend line).
Output: backtest_results.md
"""

import json
import random
import statistics
from collections import defaultdict

import config as cfg
from my_team import VERDICT_ORDER, History, assess, fit_line, is_regular

WINDOWS    = (4, 6, 8)
AHEAD      = 5
RESAMPLES  = 1000
MIN_PLAYERS = 30   # fewer different players than this -> too little data


def future_points(hist: History, pid: int, before: str) -> float | None:
    later = [m["points"] for m in hist.players[pid]["matches"] if m["kickoff"] >= before][:AHEAD]
    return statistics.mean(later) if len(later) == AHEAD else None


def is_season_regular(hist: History, pid: int, before: str) -> bool:
    mins = [m["minutes"] for m in hist.players[pid]["matches"] if m["kickoff"] < before]
    return statistics.mean(mins) >= cfg.REGULAR_AVG_MINS


def run_window(hist: History, window: int) -> tuple[list, list]:
    """Returns ([(verdict, player id, points vs peers)], [gameweeks tested])."""
    rows, tested = [], []
    for done, nxt in zip(hist.events, hist.events[1:]):
        if not done["finished"]:
            break
        before   = nxt["deadline"]
        snaps    = [hist.snapshot(pid, window, before) for pid in hist.players]
        regulars = [s for s in snaps if s["n"] == window and is_regular(s)]
        # Players are tested if they have averaged enough minutes over the season so far.
        # Using the window itself would leave out anyone who has just missed matches.
        tested_players = [s for s in snaps if s["n"] == window and is_season_regular(hist, s["id"], before)]
        future   = {s["id"]: future_points(hist, s["id"], before) for s in regulars + tested_players}
        found    = False
        for s in tested_players:
            result = assess(s, regulars)
            if "group" not in result or future[s["id"]] is None:
                continue
            peers = [(r["price"], future[r["id"]]) for r in result["group"].peers if future[r["id"]] is not None]
            if len(peers) < cfg.PEER_MIN_COUNT:
                continue
            expected = (fit_line(*zip(*peers))(s["price"]) if result["group"].trend
                        else statistics.mean(y for _, y in peers))
            rows.append((result["verdict"], s["id"], future[s["id"]] - expected))
            found = True
        if found:
            tested.append(done["id"])
    return rows, tested


def interval(by_player: dict[int, list[float]]) -> tuple[float, float]:
    """95% range, resampling whole players because one player's rows are not independent."""
    rng, ids, means = random.Random(1), list(by_player), []
    for _ in range(RESAMPLES):
        vals = [v for pid in rng.choices(ids, k=len(ids)) for v in by_player[pid]]
        means.append(statistics.mean(vals))
    means.sort()
    return means[int(.025 * RESAMPLES)], means[int(.975 * RESAMPLES)]


def main():
    with open("data/match_history.json") as f:
        hist = History(json.load(f))
    last_gw = max(f["gw"] for f in hist.fixtures.values())
    out = [
        "# My Team verdict backtest", "",
        f"Completed matches up to GW{last_gw}. Points per match over the next {AHEAD} matches, "
        "minus the same peers' average (0 = no different from peers).", "",
    ]
    for window in WINDOWS:
        rows, tested = run_window(hist, window)
        out += [f"## {window}-match window", ""]
        if not rows:
            out += ["Too little data: no gameweek has enough matches both before and after it.", ""]
            continue
        out += [f"Verdicts tested after GW{tested[0]} to GW{tested[-1]} ({len(tested)} gameweeks).", "",
                "| Verdict | Verdicts given | Different players | Next 5 vs peers | 95% range | Reading |",
                "|---|---|---|---|---|---|"]
        groups = defaultdict(lambda: defaultdict(list))
        for v, pid, diff in rows:
            groups[v][pid].append(diff)
        for v in VERDICT_ORDER:
            if v not in groups:
                if v != "Not enough data":
                    out.append(f"| {v} | 0 | 0 | – | – | No cases |")
                continue
            by_player = groups[v]
            vals = [x for xs in by_player.values() for x in xs]
            if len(by_player) < MIN_PLAYERS:
                ci, reading = "–", "Too little data"
            else:
                lo, hi  = interval(by_player)
                ci      = f"{lo:+.2f} to {hi:+.2f}"
                reading = "Below peers" if hi < 0 else "Above peers" if lo > 0 else "No clear difference"
            out.append(f"| {v} | {len(vals)} | {len(by_player)} | {statistics.mean(vals):+.2f} | {ci} | {reading} |")
        out.append("")
    out += [
        "## Limits", "",
        "- Test gameweeks overlap heavily, so they act like only one or two separate tests. "
        "The ranges allow for repeated players but not for this, so they are narrower than they should be.",
        "- Many groups are compared at once, so one apparent difference can appear by chance.",
        "- Past injury status isn't available, so it plays no part.",
        f"- Tested players averaged {cfg.REGULAR_AVG_MINS}+ minutes a match over the season up to that date.",
        "",
    ]
    text = "\n".join(out)
    with open("backtest_results.md", "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
