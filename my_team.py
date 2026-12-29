"""
my_team.py
Judges each player in your squad over their club's last few completed matches.
Method and definitions: see "My Team tab" in CLAUDE.md. Settings: config.py.

Reads:   data/match_history.json, data/my_squad.json, data/merged_players.json
Outputs: data/my_team.json   (always written; holds a message if something failed)
"""

import json
import math
import statistics
import sys
import traceback
from collections import Counter, defaultdict

import config as cfg
from merge import CS_PTS, GOAL_PTS

ASSIST_PTS    = 3
DC_THRESHOLD  = {"DEF": 10, "MID": 12, "FWD": 12}
VERDICT_ORDER = ["Review", "Availability", "Watch", "Running hot", "Unlucky, hold",
                 "Not enough data", "Keep"]

# Parts of xFPL used to explain a verdict
PARTS = ("appearance", "chances", "defence")


# ---------------------------------------------------------------------------
# Match-level xFPL
# ---------------------------------------------------------------------------

def clamp(v: float) -> float:
    return max(cfg.ADJUST_MIN, min(cfg.ADJUST_MAX, v))


def expected_conceded_deduction(lam: float) -> float:
    """Average of floor(goals / 2) when goals follow a Poisson distribution with mean lam."""
    return lam / 2 - (1 - math.exp(-2 * lam)) / 4


class History:
    """All completed matches, with the fixture-adjusted xFPL of every appearance."""

    def __init__(self, raw: dict):
        self.teams    = {int(k): v for k, v in raw["teams"].items()}
        self.fixtures = {int(k): v for k, v in raw["fixtures"].items()}
        self.players  = {int(k): v for k, v in raw["players"].items()}
        self.events   = raw["events"]
        self._team_matches()
        self._multipliers()
        for p in self.players.values():
            p["matches"] = sorted(
                (self._score(m, p["position"]) for m in p["matches"]),
                key=lambda m: (m["kickoff"], m["fixture"]),
            )

    def _club(self, m: dict) -> int:
        f = self.fixtures[m["fixture"]]
        return f["home"] if m["home"] else f["away"]

    def _team_matches(self) -> None:
        """
        Team xG = sum of its players' xG in that match. Team xGC = the highest xGC of any
        of its players, i.e. someone on the pitch throughout (normally the goalkeeper).
        The club comes from the fixture, so transfers are credited to the right team.
        """
        self.team_xg  = defaultdict(float)
        self.team_xgc = defaultdict(float)
        for p in self.players.values():
            for m in p["matches"]:
                key = (m["fixture"], self._club(m))
                self.team_xg[key] += m["xg"]
                self.team_xgc[key] = max(self.team_xgc[key], m["xgc"])

    def _multipliers(self) -> None:
        """(attack, defence) multipliers per (fixture, club), using only earlier matches."""
        by_club = defaultdict(list)
        for fid, f in self.fixtures.items():
            for club in (f["home"], f["away"]):
                by_club[club].append((f["kickoff"], fid))
        for lst in by_club.values():
            lst.sort()

        def form_before(club: int, kickoff: str):
            prior = [fid for k, fid in by_club[club] if k < kickoff][-cfg.ROLLING_MATCHES:]
            if len(prior) < cfg.MIN_PRIOR_GAMES:
                return None
            return (statistics.mean(self.team_xg[fid, club]  for fid in prior),
                    statistics.mean(self.team_xgc[fid, club] for fid in prior))

        self.mult = {}
        for fid, f in self.fixtures.items():
            forms = {c: form_before(c, f["kickoff"]) for c in by_club}
            known = [v for v in forms.values() if v]
            for club, opp in ((f["home"], f["away"]), (f["away"], f["home"])):
                if not forms[opp]:
                    self.mult[fid, club] = (1.0, 1.0)
                    continue
                opp_xg, opp_xgc = forms[opp]
                avg_xg  = statistics.mean(v[0] for v in known)
                avg_xgc = statistics.mean(v[1] for v in known)
                self.mult[fid, club] = (
                    clamp(avg_xgc / opp_xgc) if opp_xgc > 0 else cfg.ADJUST_MAX,
                    clamp(avg_xg / opp_xg)   if opp_xg  > 0 else cfg.ADJUST_MAX,
                )

    def _score(self, m: dict, pos: str) -> dict:
        """
        Adds xFPL parts to one match. Bonus is left out here because it is a season
        average that depends on the date we are looking from (see snapshot()).
        """
        f    = self.fixtures[m["fixture"]]
        club = self._club(m)
        out  = {**m, "gw": f["gw"], "kickoff": f["kickoff"], "club": club,
                "opponent": f["away"] if m["home"] else f["home"]}
        mins = m["minutes"]
        zero = dict.fromkeys((*PARTS, "saves_pts", "dc_pts", "plain_chances", "plain_defence",
                              "actual_attack", "actual_defence"), 0.0)
        if mins <= 0:
            return {**out, **zero, "xfpl_base": 0.0}

        atk, dfn = self.mult[m["fixture"], club]
        team_xgc = self.team_xgc[m["fixture"], club]
        chances  = m["xg"] * GOAL_PTS[pos] + m["xa"] * ASSIST_PTS

        def defence(xgc: float) -> float:
            pts = math.exp(-xgc) * CS_PTS[pos] if mins >= 60 else 0.0
            if pos in ("GKP", "DEF"):   # only goals conceded while on the pitch count
                pts -= expected_conceded_deduction(xgc * min(mins, 90) / 90)
            return pts

        parts = {
            "appearance":    2.0 if mins >= 60 else 1.0,
            "chances":       chances * atk,
            "defence":       defence(team_xgc * dfn),
            "saves_pts":     float(m["saves"] // 3) if pos == "GKP" else 0.0,
            "dc_pts":        2.0 if m["dc"] >= DC_THRESHOLD.get(pos, math.inf) else 0.0,
            # Same sums without the fixture adjustment, and what actually happened
            "plain_chances": chances,
            "plain_defence": defence(team_xgc),
            "actual_attack": m["goals"] * GOAL_PTS[pos] + m["assists"] * ASSIST_PTS,
            "actual_defence": m["cs"] * CS_PTS[pos] - (m["gc"] // 2 if pos in ("GKP", "DEF") else 0),
        }
        base = sum(parts[k] for k in (*PARTS, "saves_pts", "dc_pts"))
        return {**out, **parts, "xfpl_base": base}

    def snapshot(self, pid: int, window: int, before: str | None = None) -> dict:
        """
        One player's form over their last `window` matches. With `before` (a time), only
        matches that kicked off earlier are used, at the price of the last of them.
        """
        p       = self.players[pid]
        past    = [m for m in p["matches"] if before is None or m["kickoff"] < before]
        played  = [m for m in past if m["minutes"] > 0]
        bonus   = sum(m["bonus"] for m in played) / len(played) if played else 0.0
        matches = [{**m, "xfpl": m["xfpl_base"] + (bonus if m["minutes"] > 0 else 0.0)}
                   for m in past[-window:]]
        snap = {
            "id": pid, "name": p["name"], "position": p["position"],
            "team":    p["team"] if before is None or not past else past[-1]["club"],
            "price":   p["price"] if before is None or not past else past[-1]["price"],
            "n":       len(matches), "matches": matches, "avg_bonus": bonus,
            "missed":  sum(m["minutes"] == 0 for m in matches),
            "avg_mins": statistics.mean(m["minutes"] for m in matches) if matches else 0.0,
        }
        if matches:
            for key in ("points", "xfpl", *PARTS, "plain_chances", "plain_defence",
                        "actual_attack", "actual_defence", "bonus"):
                snap["w_" + key] = weighted_mean([m[key] for m in matches])
        return snap


def weighted_mean(values: list[float]) -> float:
    """`values` run oldest to newest; the newest has weight 1.0."""
    weights = [cfg.MATCH_DECAY ** k for k in range(len(values))][::-1]
    return sum(v * w for v, w in zip(values, weights)) / sum(weights)


# ---------------------------------------------------------------------------
# Peers
# ---------------------------------------------------------------------------

def is_regular(s: dict) -> bool:
    return s["n"] >= cfg.MIN_MATCHES and s["avg_mins"] >= cfg.REGULAR_AVG_MINS


def percentile_rank(value: float, others: list[float]) -> float:
    """Share of `others` below `value`, 0-100; ties count half."""
    return 100 * (sum(o < value for o in others) + 0.5 * sum(o == value for o in others)) / len(others)


def quantile75(values: list[float]) -> float:
    return statistics.quantiles(values, n=4, method="inclusive")[2]


def fit_line(xs: list[float], ys: list[float]):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    var    = sum((x - mx) ** 2 for x in xs)
    slope  = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var if var else 0.0
    return lambda x: my + slope * (x - mx)


class PeerGroup:
    """Closest-priced regulars in the same position, or a price trend line if too few."""

    def __init__(self, player: dict, regulars: list[dict]):
        same = [r for r in regulars if r["position"] == player["position"] and r["id"] != player["id"]]
        # Ties go to whoever played more minutes; recent points are never used
        same.sort(key=lambda r: (round(abs(r["price"] - player["price"]), 1), -r["avg_mins"], r["id"]))
        near = [r for r in same if round(abs(r["price"] - player["price"]), 1) <= cfg.PEER_PRICE_RANGE]
        self.price = player["price"]
        self.trend = len(near) < cfg.PEER_MIN_COUNT
        self.peers = same if self.trend else near[:cfg.PEER_COUNT]
        self.usable = len(self.peers) >= cfg.PEER_MIN_COUNT
        prices = [r["price"] for r in self.peers]
        self.low_confidence = bool(self.trend and prices and
                                   not min(prices) <= self.price <= max(prices))

    def compare(self, key: str, value: float) -> dict:
        """Median, 75th percentile and the player's percentile for one average."""
        ys = [r[key] for r in self.peers]
        if not self.trend:
            return {"median": statistics.median(ys), "p75": quantile75(ys),
                    "pct": percentile_rank(value, ys)}
        line   = fit_line([r["price"] for r in self.peers], ys)
        mid    = line(self.price)
        spread = [y - line(r["price"]) for r, y in zip(self.peers, ys)]
        return {"median": mid, "p75": mid + quantile75(spread),
                "pct": percentile_rank(value - mid, spread)}

    def match_bar(self) -> float:
        """The xFPL a single match is measured against."""
        if self.trend:
            return self.compare("w_xfpl", 0.0)["median"]
        return statistics.median(m["xfpl"] for r in self.peers for m in r["matches"])


# ---------------------------------------------------------------------------
# Verdict and explanation
# ---------------------------------------------------------------------------

def in_bottom_third(comparison: dict) -> bool:
    return comparison["pct"] < cfg.BOTTOM_PERCENTILE - 1e-9   # tolerance for rounding error


def scaled(threshold: int, n: int) -> int:
    """A threshold out of 6 matches, scaled to n matches and rounded up."""
    return -(-threshold * n // cfg.VERDICT_BASE_MATCHES)


def verdict(n: int, missed: int, below: int, pts: dict, xfpl: dict, avg_pts: float, avg_xfpl: float) -> str:
    if missed >= scaled(cfg.MISSED_FOR_AVAILABILITY, n):
        return "Availability"
    xfpl_low = in_bottom_third(xfpl)
    if xfpl_low and avg_pts >= pts["median"]:
        return "Running hot"
    if below >= scaled(cfg.BELOW_FOR_REVIEW, n) and xfpl_low:
        return "Review"
    if below >= scaled(cfg.BELOW_FOR_WATCH, n) and avg_xfpl < xfpl["median"]:
        return "Watch"
    if in_bottom_third(pts) and avg_xfpl >= xfpl["median"]:
        return "Unlucky, hold"
    return "Keep"


def assess(player: dict, regulars: list[dict]) -> dict:
    """Verdict plus the comparison behind it, for one snapshot."""
    if player["n"] < cfg.MIN_MATCHES:
        return {"verdict": "Not enough data"}
    group = PeerGroup(player, regulars)
    if not group.usable:
        return {"verdict": "Not enough data"}
    pts   = group.compare("w_points", player["w_points"])
    xfpl  = group.compare("w_xfpl",   player["w_xfpl"])
    bar   = group.match_bar()
    below = sum(m["xfpl"] < bar for m in player["matches"])
    return {
        "verdict": verdict(player["n"], player["missed"], below, pts, xfpl,
                           player["w_points"], player["w_xfpl"]),
        "points": pts, "xfpl": xfpl, "match_bar": bar, "below": below, "group": group,
    }


def explain(player: dict, result: dict) -> str:
    """One plain-English sentence on the most likely cause."""
    v = result["verdict"]
    if v == "Not enough data":
        return (f"Only {player['n']} completed match{'' if player['n'] == 1 else 'es'} on record, too few to judge."
                if player["n"] < cfg.MIN_MATCHES else "Too few comparable players to judge.")
    if v == "Availability":
        return f"Minutes: missed {player['missed']} of the last {player['n']} matches, which count as zero."

    if result["group"].low_confidence:
        others = [r["w_xfpl"] for r in result["group"].peers]
        beaten = sum(o < player["w_xfpl"] for o in others)
        return (f"Rough guess only: no regular in this position costs a similar amount. "
                f"xFPL per match beats {beaten} of the {len(others)} others.")

    # Gap between actual points and xFPL, split by where it came from
    luck = {
        "finishing": player["w_actual_attack"] - player["w_plain_chances"],
        "clean sheets": player["w_actual_defence"] - player["w_plain_defence"],
        "fixtures": (player["w_plain_chances"] - player["w_chances"])
                    + (player["w_plain_defence"] - player["w_defence"]),
        "bonus": player["w_bonus"] - weighted_mean(
            [player["avg_bonus"] if m["minutes"] > 0 else 0.0 for m in player["matches"]]),
    }
    if v == "Running hot":
        return {
            "finishing":    "Finishing luck: goals and assists are ahead of the chances behind them, so points may drop.",
            "clean sheets": "Clean sheets: the team has conceded less than the chances it allowed, so points may drop.",
            "fixtures":     "Kind fixtures: easier opponents have flattered the points total.",
            "bonus":        "Bonus: more bonus points than usual, so points may drop.",
        }[max(luck, key=luck.get)]
    if v == "Unlucky, hold":
        return {
            "finishing":    "Finishing luck: the chances are there, but goals and assists haven't followed.",
            "clean sheets": "Clean sheets: the team has conceded more than the chances it allowed.",
            "fixtures":     "Hard fixtures: performances have been good for the opponents faced.",
            "bonus":        "Bonus: fewer bonus points than usual.",
        }[min(luck, key=luck.get)]

    gaps = {k: player["w_" + k] - result["group"].compare("w_" + k, 0.0)["median"] for k in PARTS}
    low  = min(gaps, key=gaps.get)
    if v in ("Review", "Watch"):
        if gaps[low] >= -0.05:
            return "No single cause: small shortfalls in bonus, saves or defensive contributions add up."
        return {
            "appearance": "Minutes: playing less than similarly priced players.",
            "chances":    "Chances created: fewer goal and assist chances than peers.",
            "defence":    "Clean sheets: the team allows more chances than peers' teams.",
        }[low]
    # Keep
    if player["w_xfpl"] < result["xfpl"]["median"]:
        return "Slightly below peers overall, but not consistently enough to act on."
    high = max(gaps, key=gaps.get)
    if gaps[high] <= 0.05:
        return "Level with peers, helped by bonus, saves or defensive contributions."
    return {
        "appearance": "Minutes: on the pitch more reliably than similarly priced players.",
        "chances":    "Chances created: more goal and assist chances than peers.",
        "defence":    "Clean sheets: the team allows fewer chances than peers' teams.",
    }[high]


def minutes_trend(matches: list[dict]) -> str:
    """Compares the latest three matches with the ones before."""
    mins = [m["minutes"] for m in matches]
    if len(mins) < 4:
        return "steady"
    change = statistics.mean(mins[-3:]) - statistics.mean(mins[:-3])
    return "rising" if change >= 15 else "falling" if change <= -15 else "steady"


# ---------------------------------------------------------------------------
# Replacements
# ---------------------------------------------------------------------------

def next5_xfpl(row: dict | None) -> float | None:
    """Existing forward xFPL (per match) x number of fixtures in the next 5 gameweeks."""
    if not row or row.get("xfpl") is None:
        return None
    return row["xfpl"] * sum(len(slot["fixtures"]) for slot in row["fixtures"][:5])


def suggest_replacements(player: dict, squad: list[dict], bank: float,
                         merged: dict[int, dict], regular_ids: set[int]) -> list[dict]:
    owned      = {s["id"] for s in squad}
    club_count = Counter(s["team"] for s in squad if s["id"] != player["id"])
    budget     = round(player["price"] + bank, 1)
    current    = next5_xfpl(merged.get(player["id"]))
    options    = []
    for row in merged.values():
        total = next5_xfpl(row)
        if (row["position"] != player["position"] or row["id"] in owned or row["status"] != "a"
                or row["price"] > budget or club_count[row["team_id"]] >= cfg.MAX_PER_CLUB
                or row["id"] not in regular_ids or total is None
                or (current is not None and total <= current)):
            continue
        options.append({
            "name": row["web_name"], "team": row["team_short"], "price": row["price"],
            "next5": round(total, 1),
            "gain":  round(total - current, 1) if current is not None else None,
        })
    options.sort(key=lambda o: -o["next5"])
    return options[:cfg.REPLACEMENT_COUNT]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def r2(d: dict) -> dict:
    return {k: round(v, 2) for k, v in d.items()}


def build_card(pid: int, hist: History, squad: list[dict], regulars: list[dict],
               bank: float, merged: dict[int, dict]) -> dict:
    snap = next(s for s in squad if s["id"] == pid)
    if "matches" not in snap:
        return {**snap, "verdict": "Not enough data", "reason": "FPL did not return this player's match history."}
    info   = hist.players[pid]
    result = assess(snap, regulars)
    card = {
        "id": pid, "name": snap["name"], "team": hist.teams.get(snap["team"], "?"),
        "position": snap["position"], "price": snap["price"],
        "status": info["status"], "news": info["news"],
        "verdict": result["verdict"], "reason": explain(snap, result),
        "n": snap["n"], "missed": snap["missed"],
        "avg_mins": round(snap["avg_mins"]), "minutes_trend": minutes_trend(snap["matches"]),
        "matches": [{
            "gw": m["gw"], "opponent": hist.teams.get(m["opponent"], "?"), "home": m["home"],
            "minutes": m["minutes"], "points": m["points"], "xfpl": round(m["xfpl"], 2),
        } for m in snap["matches"]],
        "fixtures": (merged.get(pid) or {}).get("fixtures", []),
    }
    if snap["n"]:
        card["avg_points"], card["avg_xfpl"] = round(snap["w_points"], 2), round(snap["w_xfpl"], 2)
    if "group" in result:
        g = result["group"]
        card.update({
            "points": r2(result["points"]), "xfpl": r2(result["xfpl"]),
            "match_bar": round(result["match_bar"], 2), "below": result["below"],
            "trend": g.trend, "low_confidence": g.low_confidence, "peer_total": len(g.peers),
            "peers": [{
                "name": r["name"], "team": hist.teams.get(r["team"], "?"), "price": r["price"],
                "points": round(r["w_points"], 2), "xfpl": round(r["w_xfpl"], 2),
            } for r in g.peers[:cfg.PEER_COUNT]],
        })
    if result["verdict"] in ("Review", "Availability"):
        card["replacements"] = suggest_replacements(snap, squad, bank, merged, {r["id"] for r in regulars})
        card["next5"]        = next5_xfpl(merged.get(pid))
    return card


def analyse(raw_history: dict, squad_info: dict, merged_rows: list[dict]) -> dict:
    if not squad_info.get("ok"):
        return {"ok": False, "message": squad_info.get("error", "Your squad could not be loaded.")}
    hist     = History(raw_history)
    merged   = {r["id"]: r for r in merged_rows}
    snaps    = {pid: hist.snapshot(pid, cfg.WINDOW_MATCHES) for pid in hist.players}
    regulars = [s for s in snaps.values() if is_regular(s)]

    squad = []
    for pid in squad_info["player_ids"]:
        row = merged.get(pid, {})
        squad.append(snaps.get(pid) or {
            "id": pid, "name": row.get("web_name", f"Player {pid}"), "team": row.get("team_id"),
            "position": row.get("position", "?"), "price": row.get("price", 0.0),
        })
    cards = [build_card(s["id"], hist, squad, regulars, squad_info["bank"], merged) for s in squad]
    cards.sort(key=lambda c: (VERDICT_ORDER.index(c["verdict"]), c.get("xfpl", {}).get("pct", 0)))
    return {
        "ok": True, "gw": squad_info["gw"], "current_gw": squad_info["current_gw"],
        "free_hit_skipped": squad_info["free_hit_skipped"], "bank": squad_info["bank"],
        "window": cfg.WINDOW_MATCHES, "min_matches": cfg.MIN_MATCHES,
        "price_range": cfg.PEER_PRICE_RANGE, "cards": cards,
    }


def main() -> int:
    print("=== my_team.py ===")
    try:
        data = []
        for path in ("data/match_history.json", "data/my_squad.json", "data/merged_players.json"):
            with open(path) as f:
                data.append(json.load(f))
        result = analyse(*data)
    except Exception:
        traceback.print_exc()
        result = {"ok": False, "message": "The My Team analysis failed on this run."}
    with open("data/my_team.json", "w") as f:
        json.dump(result, f)
    if result["ok"]:
        print("  Verdicts:", dict(Counter(c["verdict"] for c in result["cards"])))
    else:
        print(f"  WARNING: {result['message']}", file=sys.stderr)
    print("=== my_team.py complete ===\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
