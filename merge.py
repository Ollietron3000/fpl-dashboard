"""
merge.py
Enriches FPL player data (all sourced from the FPL API) with xFPL, xCS and
custom fixture difficulty indices:
  - Attacking difficulty (MID/FWD): opponent's xGC/game indexed 0-100
    0 = easiest (opponent leaks chances), 100 = hardest (opponent is tight defensively)
  - Defensive difficulty (GKP/DEF): opponent's xG/game indexed 0-100
    0 = easiest (opponent rarely creates), 100 = hardest (opponent attacks a lot)
Outputs:
  data/merged_players.json
"""

import json
import math
import os
import sys

os.makedirs("data", exist_ok=True)



# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

def load(path: str, label: str) -> list | dict:
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"  ERROR: {path} not found. Run {label} first.", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# xFPL calculation
# ---------------------------------------------------------------------------

GOAL_PTS = {"GKP": 10, "DEF": 6, "MID": 5, "FWD": 4}
CS_PTS   = {"GKP": 4,  "DEF": 4, "MID": 1, "FWD": 0}


def compute_hist_xfpl_per_gw(entry: dict, pos: str) -> float | None:
    """
    Historical xFPL for a single gameweek using per-match expected metrics.
    CS probability = e^(-xgc) where xgc is the player's own expected goals conceded.
    DC component omitted (FPL API does not expose per-GW DC points).
    """
    minutes = entry.get("minutes", 0)
    if not minutes:
        return None

    appearance_pts = 2.0 if minutes >= 60 else 1.0
    xg    = entry.get("xg",    0.0)
    xa    = entry.get("xa",    0.0)
    xgc   = entry.get("xgc",   0.0)
    saves = entry.get("saves", 0)
    bonus = entry.get("bonus", 0)

    cs_prob = math.exp(-xgc)

    val = (
        appearance_pts
        + xg * GOAL_PTS[pos]
        + xa * 3
        + cs_prob * CS_PTS[pos]
        + (saves / 3 if pos == "GKP" else 0)
        + bonus
    )
    return round(val, 2)


def compute_xfpl(
    player: dict,
    tid_to_form: dict[int, dict],
) -> float | None:
    """
    Expected FPL points per game played, per the methodology in CLAUDE.md.
    All per-game rates are derived from the last-5-GW window.
    Returns None if the player has no appearances in the last 5 GWs.
    """
    pos       = player["position"]
    matches   = player.get("matches_l5", 0)
    if not matches:
        return None

    avg_mins = player.get("avg_mins_l5", 0.0)

    # appearance_pts: based on last-5-GW minutes distribution
    p_60_plus      = min(1.0, avg_mins / 90)
    appearance_pts = p_60_plus * 2 + (1 - p_60_plus) * 1

    # npxG_per_game: FPL L5 xG / L5 appearances.
    npxg_per_game = player["xg_fpl_l5"] / matches if player.get("xg_fpl_l5") and matches else 0.0

    # xA_per_game: FPL L5 xA / L5 appearances.
    xa_per_game = player["xa_fpl_l5"] / matches if player.get("xa_fpl_l5") and matches else 0.0

    # cs_probability via own team's rolling-10-GW xGC (Poisson: P(0 goals) = e^-lambda)
    own_form = tid_to_form.get(player["team_id"])
    xgc_pg   = own_form.get("xgc_per_game") if own_form else None
    cs_prob  = math.exp(-xgc_pg) if xgc_pg is not None else 0.0

    cs_points = CS_PTS[pos]

    # expected_saves_per_game — GKP only; save_pct derived from last-5-GW saves
    saves_component = 0.0
    if pos == "GKP":
        opp_xg_vals = []
        for slot in player.get("fixtures", [])[:5]:
            for fix in slot.get("fixtures", []):
                opp_form = tid_to_form.get(fix["opponent"])
                if opp_form and opp_form.get("xg_per_game") is not None:
                    opp_xg_vals.append(opp_form["xg_per_game"])
        opp_xg_avg = (sum(opp_xg_vals) / len(opp_xg_vals)) if opp_xg_vals else 1.2

        saves_l5 = player.get("saves_l5", 0)
        gc_l5    = player.get("goals_conceded_l5", 0)
        denom    = saves_l5 + gc_l5
        save_pct = (saves_l5 / denom) if denom > 0 else 0.70

        saves_component = (opp_xg_avg * save_pct) / 3

    # dc_pts_per_game — DEF and MID only; 10-GW rolling average (correct per spec)
    dc_component = player.get("dc_pts_per_game", 0.0) if pos in ("DEF", "MID") else 0.0

    # avg_bonus_per_game: last-5-GW bonus divided by last-5-GW appearances
    avg_bonus = player.get("bonus_l5", 0) / matches

    xfpl = (
        appearance_pts
        + npxg_per_game * GOAL_PTS[pos]
        + xa_per_game * 3
        + cs_prob * cs_points
        + saves_component
        + dc_component
        + avg_bonus
    )

    return round(xfpl, 2)


# ---------------------------------------------------------------------------
# Fixture difficulty index calculation
# ---------------------------------------------------------------------------

def build_team_difficulty_indices(
    fpl_team_form: dict,
) -> tuple[dict[int, float], dict[int, float]]:
    """
    fpl_team_form: {str(team_id): {xg_per_game, xgc_per_game, games_used}}
    Returns two dicts keyed by int FPL team_id:
      - attacking_difficulty_index: 0 (easy) -> 100 (hard), based on opponent xGC/game
      - defensive_difficulty_index: 0 (easy) -> 100 (hard), based on opponent xG/game
    Both are min-max normalised across all 20 teams.
    """
    team_xg:  dict[int, float] = {}
    team_xgc: dict[int, float] = {}

    for tid_str, form in fpl_team_form.items():
        tid = int(tid_str)
        if form.get("xg_per_game") is not None:
            team_xg[tid]  = form["xg_per_game"]
        if form.get("xgc_per_game") is not None:
            team_xgc[tid] = form["xgc_per_game"]

    def min_max_index(values: dict[int, float], invert: bool = False) -> dict[int, float]:
        """
        Normalise to 0-100 across all teams.
        invert=True means a higher raw value maps to a LOWER index (easier fixture).
        """
        if not values:
            return {}
        lo  = min(values.values())
        hi  = max(values.values())
        rng = hi - lo if hi != lo else 1.0
        result = {}
        for tid, v in values.items():
            norm = (v - lo) / rng  # 0 = lowest raw value, 1 = highest
            if invert:
                norm = 1.0 - norm
            result[tid] = round(norm * 100, 1)
        return result

    # Attacking difficulty: based on opponent xGC/game
    # HIGH opponent xGC/game = weak defence = EASY for attacker -> invert so high xGC = low index
    atk_difficulty = min_max_index(team_xgc, invert=True)

    # Defensive difficulty: based on opponent xG/game
    # HIGH opponent xG/game = strong attack = HARD for goalkeeper/defender -> no invert
    def_difficulty = min_max_index(team_xg, invert=False)

    return atk_difficulty, def_difficulty


def difficulty_band(index: float | None) -> str:
    if index is None:
        return "unknown"
    if index <= 30:
        return "easy"
    if index <= 55:
        return "medium"
    if index <= 75:
        return "hard"
    return "brutal"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=== merge.py ===")

    fpl_players   = load("data/fpl_players.json",       "fetch_fpl.py")
    fpl_teams     = load("data/fpl_teams.json",         "fetch_fpl.py")
    fpl_team_form = load("data/fpl_team_form.json",     "fetch_fpl.py")
    last5_info    = load("data/last5_gw_info.json",     "fetch_fpl.py")

    last5_gw_set  = set(last5_info.get("gw_numbers", []))

    # --- Build difficulty indices (from FPL per-GW team form) ---
    atk_diff, def_diff = build_team_difficulty_indices(fpl_team_form)
    print(f"  Difficulty indices built for {len(atk_diff)} teams (attacking), {len(def_diff)} teams (defensive)")

    # tid_to_form: int team_id -> form dict, used for xFPL calculations
    tid_to_form: dict[int, dict] = {int(tid): form for tid, form in fpl_team_form.items()}

    # --- Merge ---
    merged     = []

    for p in fpl_players:
        # Annotate each GW slot's fixtures with custom difficulty
        fixtures_annotated = []
        pos = p["position"]

        for slot in p.get("fixtures", []):
            annotated_fixtures = []
            for fix in slot.get("fixtures", []):
                opp_id = fix["opponent"]
                atk_idx = atk_diff.get(opp_id)
                def_idx = def_diff.get(opp_id)
                fpl_team_short = fpl_teams.get(str(opp_id), {}).get("short_name", "?")
                annotated_fixtures.append({
                    **fix,
                    "opponent_short":       fpl_team_short,
                    "atk_difficulty_index": atk_idx,
                    "atk_difficulty_band":  difficulty_band(atk_idx),
                    "def_difficulty_index": def_idx,
                    "def_difficulty_band":  difficulty_band(def_idx),
                })
            fixtures_annotated.append({
                "gw":        slot["gw"],
                "is_blank":  slot["is_blank"],
                "is_double": slot["is_double"],
                "fixtures":  annotated_fixtures,
            })

        gw_history = [
            {
                **entry,
                "xfpl_hist": compute_hist_xfpl_per_gw(entry, pos),
                "xcs": (round(math.exp(-entry.get("xgc", 0.0)), 4) if entry.get("minutes", 0) >= 60 else 0) if entry.get("minutes") else None,
            }
            for entry in p.get("gw_history", [])
        ]

        # xCS per game over last 5 GWs (appearances only; 0 for sub appearances counts toward avg)
        l5_xcs     = [e["xcs"] for e in gw_history if e["gw"] in last5_gw_set and e["xcs"] is not None]
        matches_l5 = p.get("matches_l5", 0)
        xcs_l5_pg  = round(sum(l5_xcs) / matches_l5, 4) if matches_l5 > 0 and l5_xcs else None

        row = {
            **p,
            "fixtures": fixtures_annotated,
            "gw_history": gw_history,
            # xCS per game over last 5 GWs
            "xcs_l5_pg":        xcs_l5_pg,
            # Expected FPL points per game (based on last-5-GW rates)
            "xfpl":             compute_xfpl(p, tid_to_form),
        }
        merged.append(row)

    with open("data/merged_players.json", "w") as f:
        json.dump(merged, f, indent=2)

    # --- Build team-level data for the Teams tab ---
    team_fixtures_map: dict[int, list] = {}
    for row in merged:
        tid = row["team_id"]
        if tid not in team_fixtures_map:
            team_fixtures_map[tid] = row["fixtures"]   # already annotated

    teams_output = []
    for tid_str, team_info in fpl_teams.items():
        tid  = int(tid_str)
        form = tid_to_form.get(tid, {})
        teams_output.append({
            "team_id":    tid,
            "team_name":  team_info["name"],
            "team_short": team_info["short_name"],
            # atk_index: how dangerous their attack is (0=weak, 100=strong) — based on own xG/game
            "atk_index":  def_diff.get(tid),
            # def_index: how solid their defence is (0=leaky, 100=solid) — based on own xGC/game
            "def_index":  atk_diff.get(tid),
            "xg_pg":      form.get("xg_per_game"),
            "xgc_pg":     form.get("xgc_per_game"),
            "fixtures":   team_fixtures_map.get(tid, []),
        })
    teams_output.sort(key=lambda t: t["team_name"])

    with open("data/merged_teams.json", "w") as f:
        json.dump(teams_output, f, indent=2)
    print(f"  Saved {len(teams_output)} teams -> data/merged_teams.json")

    print(f"  Saved {len(merged)} players -> data/merged_players.json")
    print("=== merge.py complete ===\n")


if __name__ == "__main__":
    main()
