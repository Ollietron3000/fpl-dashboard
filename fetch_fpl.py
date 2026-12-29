"""
fetch_fpl.py
Pulls player data, upcoming fixtures, and team fixture history from the official FPL API.
Outputs:
  data/fpl_players.json     - all available players with stats
  data/fpl_fixtures.json    - all upcoming fixtures (not yet played)
  data/fpl_teams.json       - team id -> name/short_name mapping
  data/last5_gw_info.json   - last 5 completed GW numbers + earliest kickoff date (used by merge.py)
  data/fpl_team_form.json   - rolling 10-GW team xG / xGC per game (used by merge.py)
  data/match_history.json   - every player's match-by-match record (used by my_team.py, backtest.py)
  data/my_squad.json        - your FPL squad, or the reason it could not be loaded (used by my_team.py)
"""

import json
import os
import sys
import time
import requests
import truststore

# Use the Windows certificate store so HTTPS works behind antivirus TLS scanning (e.g. Avast)
truststore.inject_into_ssl()
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import FPL_TEAM_ID

FPL_BASE         = "https://fantasy.premierleague.com/api"
BOOTSTRAP        = f"{FPL_BASE}/bootstrap-static/"
FIXTURES         = f"{FPL_BASE}/fixtures/"
ELEMENT_SUMMARY  = f"{FPL_BASE}/element-summary"
DC_ROLLING_GWS   = 10  # rolling window for dc_pts / team-form calculations
FORM_GWS         =  5  # rolling window for individual player form stats

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; FPL-tool/1.0)",
    "Accept": "application/json",
}

POS_MAP = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}

os.makedirs("data", exist_ok=True)



def fetch(url: str, label: str) -> dict | list:
    print(f"  Fetching {label}...")
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if attempt == 2:
                print(f"  ERROR: Could not fetch {label}: {e}", file=sys.stderr)
                sys.exit(1)
            time.sleep(2)


def _fetch_element_summary(player_id: int) -> dict | None:
    url = f"{ELEMENT_SUMMARY}/{player_id}/"
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == 2:
                return None
            time.sleep(2)
    return None


def _parse_dc_pts(data: dict | None, position: str) -> float:
    """Rolling DC_ROLLING_GWS average of DEFCON FPL points (DEF: threshold 10, MID: threshold 12)."""
    if not data or position not in ("DEF", "MID"):
        return 0.0
    threshold = 10 if position == "DEF" else 12
    history = data.get("history", [])
    recent = sorted(history, key=lambda h: h.get("round", 0))[-DC_ROLLING_GWS:]
    if not recent:
        return 0.0
    total = sum(2 for h in recent if int(h.get("defensive_contribution", 0) or 0) >= threshold)
    return round(total / DC_ROLLING_GWS, 4)


def get_last5_gw_info(bs: dict, all_fixtures: list) -> dict:
    """
    Identifies the last FORM_GWS completed GW IDs and the earliest kickoff date in
    that window.
    """
    events    = bs.get("events", [])
    completed = sorted(
        [e for e in events if e.get("finished") or e.get("data_checked")],
        key=lambda e: e["id"],
    )
    last5_events = completed[-FORM_GWS:]
    last5_ids    = {e["id"] for e in last5_events}

    dates = [
        fix["kickoff_time"]
        for fix in all_fixtures
        if fix.get("event") in last5_ids
        and fix.get("finished")
        and fix.get("kickoff_time")
    ]
    return {
        "gw_numbers":  sorted(last5_ids),
        "cutoff_date": min(dates) if dates else None,
    }


def _parse_gw_history(data: dict | None, position: str) -> list[dict]:
    """Extract per-GW stats needed for the historical xFPL chart."""
    if not data:
        return []
    threshold = 10 if position == "DEF" else 12 if position == "MID" else None
    return [
        {
            "gw":           h["round"],
            "minutes":      int(h.get("minutes", 0) or 0),
            "xg":           round(float(h.get("expected_goals", 0) or 0), 4),
            "xa":           round(float(h.get("expected_assists", 0) or 0), 4),
            "xgc":          round(float(h.get("expected_goals_conceded", 0) or 0), 4),
            "saves":        int(h.get("saves", 0) or 0),
            "bonus":        int(h.get("bonus", 0) or 0),
            "total_points": int(h.get("total_points", 0) or 0),
            "dc":           int(h.get("defensive_contribution", 0) or 0),
            "dc_pts":       2 if threshold is not None and int(h.get("defensive_contribution", 0) or 0) >= threshold else 0,
        }
        for h in data.get("history", [])
        if h.get("round") is not None
    ]


def _parse_last5_stats(data: dict | None, last5_gw_ids: set, position: str) -> dict:
    """
    Aggregates per-player FPL stats across the last FORM_GWS gameweek rounds from
    element-summary history.  Double-GW appearances are counted individually.
    Only rounds where the player actually played (minutes > 0) are included.
    """
    empty = {
        "matches_l5": 0, "avg_mins_l5": 0.0,
        "goals_l5": 0, "assists_l5": 0, "cs_l5": 0,
        "bonus_l5": 0, "saves_l5": 0, "goals_conceded_l5": 0,
        "xg_fpl_l5": 0.0, "xa_fpl_l5": 0.0, "xgc_fpl_l5": 0.0,
        "total_pts_l5": 0, "dc_pts_l5": 0,
    }
    if not data:
        return empty

    history = data.get("history", [])
    recent  = [h for h in history if h.get("round") in last5_gw_ids and h.get("minutes", 0) > 0]
    if not recent:
        return empty

    matches    = len(recent)
    total_mins = sum(h.get("minutes", 0) for h in recent)
    threshold  = 10 if position == "DEF" else 12 if position == "MID" else None
    return {
        "matches_l5":        matches,
        "avg_mins_l5":       round(total_mins / matches, 1),
        "goals_l5":          sum(h.get("goals_scored", 0) for h in recent),
        "assists_l5":        sum(h.get("assists", 0) for h in recent),
        "cs_l5":             sum(h.get("clean_sheets", 0) for h in recent),
        "bonus_l5":          sum(h.get("bonus", 0) for h in recent),
        "saves_l5":          sum(h.get("saves", 0) for h in recent),
        "goals_conceded_l5": sum(h.get("goals_conceded", 0) for h in recent),
        "xg_fpl_l5":         round(sum(float(h.get("expected_goals", 0) or 0) for h in recent), 3),
        "xa_fpl_l5":         round(sum(float(h.get("expected_assists", 0) or 0) for h in recent), 3),
        "xgc_fpl_l5":        round(sum(float(h.get("expected_goals_conceded", 0) or 0) for h in recent), 3),
        "total_pts_l5":      sum(h.get("total_points", 0) for h in recent),
        "dc_pts_l5":         sum(
            2 for h in recent
            if threshold is not None and int(h.get("defensive_contribution", 0) or 0) >= threshold
        ),
    }


def fetch_all_element_summaries(players: list[dict]) -> dict[int, dict | None]:
    """Returns {player_id: raw element-summary dict} for every player, fetched concurrently."""
    total   = len(players)
    results: dict[int, dict | None] = {}
    done    = 0

    print(f"  Fetching element summaries for {total} players (10 workers)...")

    with ThreadPoolExecutor(max_workers=10) as ex:
        future_to = {
            ex.submit(_fetch_element_summary, p["id"]): p
            for p in players
        }
        for future in as_completed(future_to):
            p              = future_to[future]
            results[p["id"]] = future.result()
            done += 1
            if done % 100 == 0 or done == total:
                print(f"    {done}/{total} summaries fetched")

    return results


def compute_fpl_team_form(
    players: list[dict],
    raw_summaries: dict[int, dict | None],
    form_gws: int = 10,
) -> dict[str, dict]:
    """
    Aggregates per-GW element-summary data to produce rolling team xG and xGC averages.

    xG per GW  = sum of expected_goals across every player in the team that GW.
    xGC per GW = expected_goals_conceded from the GK with the most minutes that GW
                 (most reliable full-game figure); falls back to the scaled value of
                 the outfield player with the most minutes if no GK data is available.

    Returns {str(team_id): {xg_per_game, xgc_per_game, games_used}}.
    """
    from collections import defaultdict

    # team_id -> gw -> cumulative xG
    team_gw_xg:   dict[int, dict[int, float]]         = defaultdict(lambda: defaultdict(float))
    # team_id -> gw -> (xgc, minutes) for best GK seen
    team_gw_gk:   dict[int, dict[int, tuple]]         = defaultdict(dict)
    # team_id -> gw -> (scaled_xgc, minutes) outfield fallback
    team_gw_best: dict[int, dict[int, tuple]]         = defaultdict(dict)

    for p in players:
        tid  = p["team_id"]
        pos  = p["position"]
        data = raw_summaries.get(p["id"])
        if not data:
            continue

        for h in data.get("history", []):
            gw   = h.get("round")
            mins = h.get("minutes", 0)
            if not gw or not mins:
                continue

            xg  = float(h.get("expected_goals",          0) or 0)
            xgc = float(h.get("expected_goals_conceded",  0) or 0)

            team_gw_xg[tid][gw] += xg

            if pos == "GKP":
                cur = team_gw_gk[tid].get(gw)
                if cur is None or mins > cur[1]:
                    team_gw_gk[tid][gw] = (xgc, mins)
            else:
                xgc_scaled = xgc * (90 / mins)
                cur = team_gw_best[tid].get(gw)
                if cur is None or mins > cur[1]:
                    team_gw_best[tid][gw] = (xgc_scaled, mins)

    # Most-recent form_gws completed GWs across the whole dataset
    all_gws    = sorted({gw for m in team_gw_xg.values() for gw in m})
    recent_gws = set(all_gws[-form_gws:])

    result: dict[str, dict] = {}
    for p in players:
        tid = p["team_id"]
        if str(tid) in result:
            continue

        xg_vals, xgc_vals = [], []
        for gw in recent_gws:
            if gw in team_gw_xg.get(tid, {}):
                xg_vals.append(team_gw_xg[tid][gw])
            gk_entry   = team_gw_gk.get(tid, {}).get(gw)
            best_entry = team_gw_best.get(tid, {}).get(gw)
            if gk_entry:
                xgc_vals.append(gk_entry[0])
            elif best_entry:
                xgc_vals.append(best_entry[0])

        result[str(tid)] = {
            "xg_per_game":  round(sum(xg_vals)  / len(xg_vals),  4) if xg_vals  else None,
            "xgc_per_game": round(sum(xgc_vals) / len(xgc_vals), 4) if xgc_vals else None,
            "games_used":   len(xg_vals),
        }

    return result


# ---------------------------------------------------------------------------
# My Team tab inputs. Failures here must never stop the rest of the dashboard.
# ---------------------------------------------------------------------------

def _get_json(url: str) -> dict:
    """Like fetch(), but raises on failure instead of ending the program."""
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == 2:
                raise
            time.sleep(2)


def fetch_my_squad(bs: dict, team_id: int = FPL_TEAM_ID) -> dict:
    """
    Squad as of the latest gameweek deadline. Free Hit squads are temporary, so in
    a Free Hit week this returns the squad from the gameweek before.
    """
    try:
        gw = next((e["id"] for e in bs["events"] if e.get("is_current")), None)
        if gw is None:
            raise ValueError("no gameweek has started yet")
        current_gw = gw
        data = _get_json(f"{FPL_BASE}/entry/{team_id}/event/{gw}/picks/")
        while data.get("active_chip") == "freehit" and gw > 1:
            gw  -= 1
            data = _get_json(f"{FPL_BASE}/entry/{team_id}/event/{gw}/picks/")
        ids = [p["element"] for p in data["picks"]]
        if not ids:
            raise ValueError("FPL returned an empty squad")
        return {
            "ok":            True,
            "gw":            gw,
            "current_gw":    current_gw,
            "free_hit_skipped": gw != current_gw,
            "bank":          data["entry_history"]["bank"] / 10,
            "player_ids":    ids,
        }
    except Exception as e:
        print(f"  WARNING: could not load squad {team_id}: {e}", file=sys.stderr)
        return {"ok": False, "error": f"FPL did not return your squad ({type(e).__name__})."}


def build_match_history(bs: dict, all_fixtures: list, raw_summaries: dict) -> dict:
    """Match-by-match record of every player, limited to completed matches."""
    fixtures = {
        f["id"]: {"gw": f["event"], "kickoff": f["kickoff_time"], "home": f["team_h"], "away": f["team_a"]}
        for f in all_fixtures
        if f.get("finished") and f.get("kickoff_time") and f.get("event") is not None
    }
    num = lambda h, key: float(h.get(key) or 0)
    players = {}
    for p in bs["elements"]:
        summary = raw_summaries.get(p["id"])
        if not summary:
            continue
        players[p["id"]] = {
            "name":     p["web_name"],
            "team":     p["team"],
            "position": POS_MAP.get(p["element_type"], "?"),
            "price":    p["now_cost"] / 10,
            "status":   p["status"],
            "news":     p.get("news") or "",
            "matches": [
                {
                    "fixture": h["fixture"],
                    "home":    bool(h["was_home"]),
                    "price":   h["value"] / 10,
                    "minutes": int(num(h, "minutes")),
                    "points":  int(num(h, "total_points")),
                    "xg":      num(h, "expected_goals"),
                    "xa":      num(h, "expected_assists"),
                    "xgc":     num(h, "expected_goals_conceded"),
                    "goals":   int(num(h, "goals_scored")),
                    "assists": int(num(h, "assists")),
                    "cs":      int(num(h, "clean_sheets")),
                    "gc":      int(num(h, "goals_conceded")),
                    "saves":   int(num(h, "saves")),
                    "bonus":   int(num(h, "bonus")),
                    "dc":      int(num(h, "defensive_contribution")),
                }
                for h in summary.get("history", [])
                if h["fixture"] in fixtures
            ],
        }
    return {
        "events":   [{"id": e["id"], "deadline": e["deadline_time"], "finished": bool(e.get("finished"))}
                     for e in bs["events"]],
        "teams":    {t["id"]: t["short_name"] for t in bs["teams"]},
        "fixtures": fixtures,
        "players":  players,
    }


def save_my_team_inputs(bs: dict, all_fixtures: list, raw_summaries: dict) -> None:
    # Remove old copies first so a failure can never show an out-of-date squad
    for path in ("data/my_squad.json", "data/match_history.json"):
        if os.path.exists(path):
            os.remove(path)
    try:
        squad = fetch_my_squad(bs)
        with open("data/my_squad.json", "w") as f:
            json.dump(squad, f, indent=2)

        # Players who left the league are skipped by the main tabs, but their xG still
        # belongs in their old club's totals, and one could still be in the squad.
        squad_ids = set(squad.get("player_ids", []))
        summaries = dict(raw_summaries)
        leavers   = [p for p in bs["elements"]
                     if p["id"] not in summaries and (p.get("minutes") or p["id"] in squad_ids)]
        if leavers:
            summaries.update(fetch_all_element_summaries(leavers))

        history = build_match_history(bs, all_fixtures, summaries)
        with open("data/match_history.json", "w") as f:
            json.dump(history, f)
        print(f"  Saved match history for {len(history['players'])} players -> data/match_history.json")
    except Exception as e:
        print(f"  WARNING: My Team data could not be saved: {e!r}", file=sys.stderr)


def main():
    print("=== fetch_fpl.py ===")

    bs = fetch(BOOTSTRAP, "bootstrap-static")
    fx = fetch(FIXTURES,  "fixtures")

    # --- Teams ---
    teams = {}
    for t in bs["teams"]:
        teams[t["id"]] = {
            "id":         t["id"],
            "name":       t["name"],
            "short_name": t["short_name"],
            "code":       t["code"],
        }

    with open("data/fpl_teams.json", "w") as f:
        json.dump(teams, f, indent=2)
    print(f"  Saved {len(teams)} teams -> data/fpl_teams.json")

    # --- Upcoming fixtures ---
    upcoming = [
        {
            "id":              fix["id"],
            "event":           fix["event"],
            "team_h":          fix["team_h"],
            "team_a":          fix["team_a"],
            "team_h_difficulty": fix.get("team_h_difficulty"),
            "team_a_difficulty": fix.get("team_a_difficulty"),
            "kickoff_time":    fix.get("kickoff_time"),
            "finished":        fix.get("finished", False),
        }
        for fix in fx
        if not fix.get("finished") and fix.get("event") is not None
    ]
    upcoming.sort(key=lambda x: (x["event"] or 9999, x["id"]))

    with open("data/fpl_fixtures.json", "w") as f:
        json.dump(upcoming, f, indent=2)
    print(f"  Saved {len(upcoming)} upcoming fixtures -> data/fpl_fixtures.json")

    # --- Players ---
    # Find the next 5 distinct GW numbers from upcoming fixtures
    from collections import defaultdict
    next_gws: list[int] = []
    for fix in upcoming:
        gw = fix["event"]
        if gw is not None and gw not in next_gws:
            next_gws.append(gw)
        if len(next_gws) == 5:
            break
    next_gws_set = set(next_gws)

    # Build per-team GW fixture map: team_id -> gw -> list of fixtures in that GW
    team_gw_map: dict[int, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for fix in upcoming:
        gw = fix["event"]
        if gw not in next_gws_set:
            continue
        h, a = fix["team_h"], fix["team_a"]
        team_gw_map[h][gw].append({
            "gw":      gw,
            "opponent": a,
            "home":    True,
            "fdr_fpl": fix["team_h_difficulty"],
        })
        team_gw_map[a][gw].append({
            "gw":      gw,
            "opponent": h,
            "home":    False,
            "fdr_fpl": fix["team_a_difficulty"],
        })

    def build_slots(team_id: int) -> list[dict]:
        """Return a 5-element list, one slot per upcoming GW, marking blanks and doubles."""
        gw_data = team_gw_map[team_id]
        slots = []
        for gw in next_gws:
            fx = gw_data.get(gw, [])
            slots.append({
                "gw":        gw,
                "is_blank":  len(fx) == 0,
                "is_double": len(fx) >= 2,
                "fixtures":  fx,
            })
        return slots

    players = []
    for p in bs["elements"]:
        if p.get("status") == "u":  # unavailable / left club
            continue
        players.append({
            "id":            p["id"],
            "first_name":    p["first_name"],
            "second_name":   p["second_name"],
            "web_name":      p["web_name"],
            "team_id":       p["team"],
            "team_name":     teams.get(p["team"], {}).get("name", "?"),
            "team_short":    teams.get(p["team"], {}).get("short_name", "?"),
            "position":      POS_MAP.get(p["element_type"], "?"),
            "price":         p["now_cost"] / 10,
            "status":        p["status"],          # a=available, d=doubtful, i=injured, s=suspended
            "form":          float(p.get("form") or 0),
            "total_points":  p.get("total_points", 0),
            "points_per_game": float(p.get("points_per_game") or 0),
            "selected_by_percent": float(p.get("selected_by_percent") or 0),
            "minutes":       p.get("minutes", 0),
            "goals_scored":  p.get("goals_scored", 0),
            "assists":       p.get("assists", 0),
            "clean_sheets":  p.get("clean_sheets", 0),
            "goals_conceded":p.get("goals_conceded", 0),
            "saves":         p.get("saves", 0),
            "bonus":         p.get("bonus", 0),
            "bps":           p.get("bps", 0),
            "ict_index":     float(p.get("ict_index") or 0),
            "influence":     float(p.get("influence") or 0),
            "creativity":    float(p.get("creativity") or 0),
            "threat":        float(p.get("threat") or 0),
            # FPL-native xStats (Opta-sourced)
            "xg_fpl":        float(p.get("expected_goals") or 0),
            "xa_fpl":        float(p.get("expected_assists") or 0),
            "xgi_fpl":       float(p.get("expected_goal_involvements") or 0),
            "xgc_fpl":       float(p.get("expected_goals_conceded") or 0),
            # Upcoming fixtures: 5 GW slots (blank/double GWs preserved)
            "fixtures":      build_slots(p["team"]),
        })

    # --- Last-5-GW info ---
    last5_info = get_last5_gw_info(bs, fx)
    last5_ids  = set(last5_info["gw_numbers"])
    with open("data/last5_gw_info.json", "w") as f:
        json.dump(last5_info, f, indent=2)
    print(f"  Last {FORM_GWS} GWs: {sorted(last5_ids)}, cutoff: {last5_info['cutoff_date']}")

    # --- Element summaries: fetch once, use for DC pts, team form, and last-5 player stats ---
    raw_summaries = fetch_all_element_summaries(players)

    for p in players:
        summary = raw_summaries.get(p["id"])
        p["dc_pts_per_game"] = _parse_dc_pts(summary, p["position"])
        p.update(_parse_last5_stats(summary, last5_ids, p["position"]))
        p["gw_history"] = _parse_gw_history(summary, p["position"])

    with open("data/fpl_players.json", "w") as f:
        json.dump(players, f, indent=2)
    print(f"  Saved {len(players)} players -> data/fpl_players.json")

    # --- Team form: rolling xG and xGC from per-GW element-summary data ---
    team_form = compute_fpl_team_form(players, raw_summaries)
    with open("data/fpl_team_form.json", "w") as f:
        json.dump(team_form, f, indent=2)
    print(f"  Saved form data for {len(team_form)} teams -> data/fpl_team_form.json")

    # --- My Team tab (squad + match history) ---
    save_my_team_inputs(bs, fx, raw_summaries)

    print("=== fetch_fpl.py complete ===\n")


if __name__ == "__main__":
    main()
