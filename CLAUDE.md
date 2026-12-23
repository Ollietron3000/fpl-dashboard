# FPL Weekly Process

This folder contains a data pipeline that builds a weekly Fantasy Premier League analysis dashboard.

## What it does

Fetches live data from the official FPL API, enriches it with custom metrics, and generates a self-contained HTML dashboard.

Understat was previously used for shot data, but was removed in December 2026 because the site went down. Shots and key passes are no longer shown because the FPL API does not provide them. API-Football was evaluated as a replacement, but its free tier only covers seasons 2022–2024 and has no player xG/xA.

## Scripts (run in this order)

1. `fetch_fpl.py`
   - Fetches all player data from the official FPL API (bootstrap-static + fixtures endpoints)
   - Fetches per-gameweek history for every player (element-summary endpoint), including FPL/Opta xG, xA and xGC
   - Builds rolling 10-GW team xG and xGC per game from the per-player gameweek history
   - Outputs: `data/fpl_players.json`, `data/fpl_fixtures.json`, `data/fpl_teams.json`, `data/fpl_team_form.json`, `data/last5_gw_info.json`

2. `merge.py`
   - Calculates custom fixture difficulty ratings (see methodology below), xFPL and xCS
   - Outputs: `data/merged_players.json`, `data/merged_teams.json`

3. `generate_dashboard.py`
   - Reads `data/merged_players.json`
   - Writes a self-contained `fpl_dashboard.html`
   - Opens the dashboard in the default browser automatically
   
## Time Scope
	- This process should build a dashboard based on the latest available data - assume that decisions are being made for the next 5 gameweeks to be played in the current FPL season
	- For all individual player form data, statistics should be based on the last 5 gameweeks of data
	- For fixture difficulty indices (methodology outlined below), slightly more data is required, so please use the last 10 gameweeks of data for these calculations
	- Take care to account for the fact that "double" and "blank" gameweeks exist - there are some gameweeks where some teams will play 2 games, and some where some teams will not play at all

## Custom Fixture Difficulty Methodology

Each team has two difficulty metrics based on their last 10 Premier League games (team xG = sum of the team's players' FPL `expected_goals` per GW; team xGC = the goalkeeper's FPL `expected_goals_conceded` per GW, from `data/fpl_team_form.json`):

- **Attacking difficulty** (used for MID/FWD): based on the opponent's xGC (expected goals conceded) per game.
  A LOW xGC/game = opponent has a strong defence = HIGH attacking difficulty for our player.
  Index: 0 = easiest (opponent leaks lots of goals), 100 = hardest (opponent is very tight defensively).

- **Defensive difficulty** (used for GKP/DEF): based on the opponent's xG (expected goals scored) per game.
  A HIGH xG/game = opponent attacks well = HIGH defensive difficulty for our goalkeeper/defender.
  Index: 0 = easiest (opponent rarely threatens), 100 = hardest (opponent creates lots of chances).

Both indices are normalised 0–100 across all 20 Premier League teams.
Each player's next 5 fixtures are shown with the appropriate index depending on position.

## Defensive Contribution Points

Players with a position of DEF or MID can gain points for "defensive contributions". The count of defensive contributions is surfaced in the FPL API as defensive_contributions.

The logic for how players accumulate FPL points for these defensive contributions (or DEFCONs) is as follows:
- For players with position DEF, those who reach 10 DEFCONs in one match score 2 FPL points
- For players with position MID, those who reach 12 DEFCONs in one match score 2 FPL points

Please note, 2 is the maximum number of points any player can accumulate for DEFCONs in a single match - they do not get 4 points for reaching 20/24 DEFCONs respectively. 

## Running the full process

```
python fetch_fpl.py && python merge.py && python generate_dashboard.py
```

Or just ask Claude Code: "run my FPL process"

## Expected FPL Points (xFPL) — methodology

**Purpose:** A per-game estimate of a player's expected FPL points, removing the variance of actual goals and clean sheets and replacing them with their statistical expectations. Useful for comparing underlying quality independent of luck.

**Formula:**

```
xFPL = appearance_pts
     + (xG_per_game × goal_pts)
     + (xA_per_game × 3)
     + (cs_probability × cs_pts)
     + (expected_saves_per_game / 3)   [GKP only]
     + dc_pts_per_game                 [DEF and MID only]
     + avg_bonus_per_game
```

### Component definitions

**appearance_pts**
Estimated from the player's minutes distribution this season:
```
appearance_pts = (P(60+ mins) × 2) + (P(played but <60 mins) × 1)
```
Use `minutes / (games_played × 90)` as a proxy for P(60+), capped at 1.0.
Approximate games_played as `round(minutes / 90)`, with a minimum of 1.

**xG_per_game**
FPL `expected_goals` divided by games played (last 5 GWs).
Note: this includes penalty xG — the FPL API has no non-penalty xG figure.

**goal_pts** — FPL points per goal by position:
- GKP: 10
- DEF: 6
- MID: 5
- FWD: 4

**xA_per_game**
FPL `expected_assists` divided by games played (last 5 GWs). Worth 3 points for all positions.

**cs_probability**
Probability of the player's own team keeping a clean sheet, using a Poisson model:
```
cs_probability = e ^ (-team_xGC_per_game)
```
Where `team_xGC_per_game` is the player's own team's rolling average xGC over their
last 10 Premier League games, sourced from `data/fpl_team_form.json`.
This captures the defensive strength of the player's team rather than opponent attack.

**cs_pts** — FPL clean sheet points by position:
- GKP: 4
- DEF: 4
- MID: 1
- FWD: 0 (no clean sheet points for forwards)

**expected_saves_per_game** (GKP only)
```
expected_saves_per_game = opponent_xG_per_game × team_save_pct
```
Where:
- `opponent_xG_per_game` is the rolling 10-game xG average of the opponent
  (from `fpl_team_form.json`), averaged across the next 5 fixtures
- `team_save_pct` = FPL `saves` / estimated shots on target faced this season.
  If unavailable, use league average of 0.70.
Each 3 saves = 1 FPL point.

**dc_pts_per_game** (DEF and MID only; FWD and GKP are not eligible)
Rolling average of defensive contribution points over the last 10 gameweeks:
```
dc_pts_per_game = sum of DC points in last 10 GWs / 10
```
Sourced from the FPL API element-summary endpoint for each player
(`/api/element-summary/{player_id}/`), which contains per-gameweek breakdowns.
Look for the `expected_goals_conceded` or dedicated DC field — if the API does not
yet expose DC points as a distinct field, fall back to 0 and log a warning.
We are at approximately gameweek 32, so a 10-gameweek rolling window is reliable.

**avg_bonus_per_game**
FPL `bonus` divided by games_played (approximated as `round(minutes / 90)`).
Captures each player's typical bonus point return as a stable season average.

### Display
- Show `xFPL` rounded to 2 decimal places as a sortable column in the dashboard.
- Add to both the FPL stats tab and the shot data tab.
- Store the raw value in `merged_players.json`.
- Sort by `xFPL` descending by default when the column header is clicked.

### Intentional exclusions
- Penalty deductions, own goals, goals conceded deductions (-1 per 2 goals for GKP/DEF):
  high variance, low frequency, add noise rather than signal
- Yellow/red cards: same reasoning

### Dashboard display metrics 

The metrics surfaced in the dashboard should vary depending on the position the user is looking at - the options being All, GKP, DEF, MID and FWD.

All of the above selections should display the following fields, in this order:
- Player (+ availability status)
- Position
- Team
- Value
- Selected %
- Appearances (L5)
- Average mins (L5)
- Pts per game
- xFPL (with small horizontal bar visualisation)

Following the above fields, the positional selections should show the following fields, again all in the order specified. For all of these, the next 5 fixtures and their difficulty should be displayed as pills.

All:
- Total Goals + Assists (G/A) - L5
- xGI per game - L5
- Total Clean sheets - L5
- xCS per game - L5
- DEFCON points per game - L5
- Bonus points (not BPS) per game - L5

GKP:
- Total Clean sheets - L5
- xCS per game - L5
- Saves per game - L5
- Bonus points per game - L5

DEF: 
- Total Goals + Assists (G/A) - L5
- xGI per game - L5
- Total Clean sheets - L5
- xCS per game - L5
- DEFCON points per game - L5
- Bonus points (not BPS) per game - L5

MID: 
- Total goals - L5
- xG per game - L5
- Total assists - L5
- xA per game - L5
- Total Clean sheets - L5
- xCS per game - L5
- DEFCON points per game - L5
- Bonus points (not BPS) per game - L5

FWD:
- Total goals - L5
- xG per game - L5
- Total assists - L5
- xA per game - L5
- Bonus points (not BPS) per game - L5

On each of the tabs, I want the fields to be in defined sections of the table, to break it up visually a bit. These sections will be:
- Player details (name through to selected %)
- Playing time (appearances and avg mins)
- FPL points (pts per game and xFPL)
- Attacking stats (anything involving goals, assists, xG, xA, xGI)
- Defensive stats (anything involving clean sheets, xCS, saves, DEFCON points)
- Bonus (just bonus points per game)

I would like all of these sections to be collapsible with a right-pointing arrow, so the user can clean out the visualisation to their desire.


## Requirements

```
pip install requests truststore
```
