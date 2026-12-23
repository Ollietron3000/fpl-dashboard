"""
fetch_understat.py
Fetches Understat (understat.com) data via their POST API:
  1. Season-level player shot data (shots, xG, xA, npxG, key_passes)
  2. Team xG/xGC per game derived from player aggregates + FPL xGC data
Outputs:
  data/understat_players.json  - player-level shot stats
  data/understat_team_form.json - team xG / xGC averages over the season
"""

import json
import os
import sys
import time
import requests
import truststore

# Use the Windows certificate store so HTTPS works behind antivirus TLS scanning (e.g. Avast)
truststore.inject_into_ssl()

BASE_URL = "https://understat.com"
LEAGUE   = "EPL"
SEASON   = "2026"

HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "X-Requested-With": "XMLHttpRequest",
    "Content-Type":    "application/x-www-form-urlencoded",
    "Referer":         f"https://understat.com/league/{LEAGUE}/{SEASON}",
}

os.makedirs("data", exist_ok=True)


def post(url: str, data: dict, label: str) -> dict | None:
    print(f"  Fetching {label}...")
    for attempt in range(3):
        try:
            r = requests.post(url, headers=HEADERS, data=data, timeout=20)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if attempt == 2:
                print(f"  ERROR fetching {label}: {e}", file=sys.stderr)
                return None
            time.sleep(3)
    return None


# ---------------------------------------------------------------------------
# 1.  Player data
# ---------------------------------------------------------------------------

def fetch_players() -> list[dict]:
    url  = f"{BASE_URL}/main/getPlayersStats"
    resp = post(url, {"league": LEAGUE, "season": SEASON}, f"Understat players ({LEAGUE} {SEASON})")
    if not resp or not resp.get("success"):
        print("  WARNING: Could not fetch player data from Understat.", file=sys.stderr)
        return []

    players = []
    for p in resp.get("players", []):
        shots       = int(p.get("shots", 0) or 0)
        xg          = float(p.get("xG", 0) or 0)
        xg_per_shot = round(xg / shots, 4) if shots > 0 else None
        players.append({
            "understat_id":    p.get("id"),
            "player_name":     p.get("player_name", ""),
            "team_title":      p.get("team_title", ""),
            "games":           int(p.get("games", 0) or 0),
            "time":            int(p.get("time", 0) or 0),
            "goals":           int(p.get("goals", 0) or 0),
            "assists":         int(p.get("assists", 0) or 0),
            "shots":           shots,
            "shots_on_target": int(p.get("shots_on_target", 0) or 0),
            "xG":              xg,
            "xA":              float(p.get("xA", 0) or 0),
            "npxG":            float(p.get("npxG", 0) or 0),
            "npxG_per_90":     None,
            "xG_per_shot":     xg_per_shot,
            "key_passes":      int(p.get("key_passes", 0) or 0),
            "yellow_cards":    int(p.get("yellow_cards", 0) or 0),
            "red_cards":       int(p.get("red_cards", 0) or 0),
        })

    print(f"  Parsed {len(players)} players from Understat")
    return players


# ---------------------------------------------------------------------------
# 2.  Team form derived from player aggregates + FPL xGC data
#
# Understat team pages no longer embed match-level data in HTML.
# We derive team xG/game from summing player xG per team (Understat), and
# team xGC/game from the GK's season xgc_fpl / games_played (FPL).
# ---------------------------------------------------------------------------

def build_team_form(us_players: list[dict]) -> dict:
    """
    Returns a dict keyed by Understat team title with xg_per_game,
    xgc_per_game (from FPL fallback), and games_used.
    """
    from collections import defaultdict

    # Aggregate Understat player xG by team
    team_xg:    dict[str, float] = defaultdict(float)
    team_games: dict[str, int]   = {}  # max games played by any player = approx team games

    for p in us_players:
        title = p.get("team_title", "")
        if not title or "," in title:  # skip mid-season transfers listed as "TeamA,TeamB"
            continue
        team_xg[title] += p.get("xG", 0.0)
        g = p.get("games", 0)
        if g > team_games.get(title, 0):
            team_games[title] = g

    # Load FPL player data for xGC
    fpl_xgc: dict[str, float] = {}     # fpl team name -> xgc per game
    fpl_games: dict[str, int] = {}
    try:
        with open("data/fpl_players.json") as f:
            fpl_players = json.load(f)
        # For each team, find the GK with most minutes (most representative season xGC)
        best_gk: dict[str, dict] = {}
        for p in fpl_players:
            if p.get("position") != "GKP":
                continue
            tname = p.get("team_name", "")
            mins  = p.get("minutes", 0)
            if mins > best_gk.get(tname, {}).get("minutes", -1):
                best_gk[tname] = p
        for tname, gk in best_gk.items():
            mins = gk.get("minutes", 0)
            if mins > 0:
                games_played = round(mins / 90)
                fpl_xgc[tname.lower()]  = round(gk.get("xgc_fpl", 0.0) / games_played, 4)
                fpl_games[tname.lower()] = games_played
    except FileNotFoundError:
        print("  WARNING: data/fpl_players.json not found; xGC will be None.", file=sys.stderr)

    # Map FPL team name (as returned by FPL API, lowercase) -> Understat team title
    FPL_TO_US = {
        "arsenal":            "Arsenal",
        "aston villa":        "Aston Villa",
        "bournemouth":        "Bournemouth",
        "brentford":          "Brentford",
        "brighton":           "Brighton",
        "chelsea":            "Chelsea",
        "coventry city":      "Coventry",
        "crystal palace":     "Crystal Palace",
        "everton":            "Everton",
        "fulham":             "Fulham",
        "hull city":          "Hull",
        "ipswich town":       "Ipswich",
        "leeds":              "Leeds",
        "liverpool":          "Liverpool",
        "man city":           "Manchester City",
        "man utd":            "Manchester United",
        "newcastle":          "Newcastle United",
        "nott'm forest":      "Nottingham Forest",
        "spurs":              "Tottenham",
        "sunderland":         "Sunderland",
    }
    us_to_xgc: dict[str, float] = {}
    us_to_games: dict[str, int] = {}
    for fpl_name, us_title in FPL_TO_US.items():
        if fpl_name in fpl_xgc:
            us_to_xgc[us_title]   = fpl_xgc[fpl_name]
            us_to_games[us_title] = fpl_games.get(fpl_name, 0)

    form = {}
    for us_title, total_xg in team_xg.items():
        n = team_games.get(us_title, 0)
        xg_pg  = round(total_xg / n, 4) if n > 0 else None
        xgc_pg = us_to_xgc.get(us_title)
        games  = us_to_games.get(us_title, n)
        form[us_title] = {
            "xg_per_game":  xg_pg,
            "xgc_per_game": xgc_pg,
            "games_used":   games,
        }

    return form


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=== fetch_understat.py ===")

    # 1. Season-level player stats
    players = fetch_players()
    if not players:
        print("  ERROR: No Understat player data - keeping existing files.", file=sys.stderr)
        sys.exit(1)

    with open("data/understat_players.json", "w") as f:
        json.dump(players, f, indent=2)
    print(f"  Saved {len(players)} players -> data/understat_players.json")

    # 2. Team form (derived from season-level player aggregates + FPL xGC)
    team_form = build_team_form(players)

    with open("data/understat_team_form.json", "w") as f:
        json.dump(team_form, f, indent=2)
    print(f"  Saved form data for {len(team_form)} teams -> data/understat_team_form.json")

    print("=== fetch_understat.py complete ===\n")


if __name__ == "__main__":
    main()
