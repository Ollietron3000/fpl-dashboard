"""
generate_dashboard.py
Reads data/merged_players.json and writes a self-contained fpl_dashboard.html.
Opens the dashboard in the default browser automatically.
"""

import json
import os
import sys
import webbrowser
from datetime import datetime
from pathlib import Path


def load(path: str) -> list:
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"ERROR: {path} not found. Run merge.py first.", file=sys.stderr)
        sys.exit(1)


STATUS_LABELS = {
    "a": "",
    "d": "Doubt",
    "i": "Inj",
    "s": "Sus",
    "n": "NA",
    "u": "Unavail",
}

STATUS_COLOURS = {
    "a": "",
    "d": "#EF9F27",
    "i": "#E24B4A",
    "s": "#E24B4A",
    "n": "#888",
    "u": "#888",
}


def load_my_team() -> dict:
    """My Team results. If they are missing, the tab shows a message instead."""
    try:
        with open("data/my_team.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"ok": False, "message": "The My Team analysis did not run this time."}


def build_html(players: list, teams: list, my_team: dict, generated_at: str) -> str:
    my_team_json = json.dumps(my_team).replace("</", "<\\/")
    players_json = json.dumps(players)
    teams_json   = json.dumps(teams)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>FPL Dashboard – {generated_at}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;font-size:13px;
  background:#0f1623;color:#dce6f0;min-height:100vh}}
header{{background:#19253a;border-bottom:1px solid #2a3d56;padding:12px 20px;
  display:flex;align-items:center;gap:16px;flex-wrap:wrap}}
header h1{{font-size:16px;font-weight:600;color:#fff}}
header .meta{{font-size:11px;color:#7890a8;margin-left:auto}}
.tab-bar{{background:#19253a;border-bottom:1px solid #2a3d56;padding:0 20px;display:flex;gap:0}}
.tab-btn{{padding:10px 18px;font-size:13px;border:none;border-bottom:2px solid transparent;
  background:none;color:#7890a8;cursor:pointer;margin-bottom:-1px;transition:all .15s}}
.tab-btn.active{{color:#00c9a7;border-bottom-color:#00c9a7;font-weight:600}}
.tab-btn:hover:not(.active){{color:#dce6f0}}
.toolbar{{background:#19253a;border-bottom:1px solid #2a3d56;padding:10px 20px;
  display:flex;flex-wrap:wrap;gap:10px;align-items:center}}
.pos-btn{{padding:5px 12px;font-size:12px;border-radius:6px;border:1px solid #2a3d56;
  background:#1f2e45;color:#7890a8;cursor:pointer;transition:all .15s}}
.pos-btn.active{{background:#00c9a7;color:#0f1623;border-color:#00c9a7;font-weight:600}}
.pos-btn:hover:not(.active){{color:#dce6f0;border-color:#4a5f78}}
input[type=text]{{padding:6px 10px;border:1px solid #2a3d56;border-radius:6px;
  font-size:12px;width:160px;outline:none;background:#1f2e45;color:#dce6f0}}
input[type=text]:focus{{border-color:#00c9a7}}
.filter-group{{display:flex;align-items:center;gap:6px;font-size:12px;color:#7890a8}}
.filter-group input[type=number]{{width:58px;padding:5px 8px;border:1px solid #2a3d56;
  border-radius:6px;font-size:12px;outline:none;background:#1f2e45;color:#dce6f0}}
.count{{font-size:11px;color:#7890a8;margin-left:auto}}
.wrap{{overflow-x:auto;margin:0}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;background:#19253a;
  border-bottom:1px solid #2a3d56}}
th{{background:#1f2e45;padding:8px 10px;text-align:left;font-weight:500;font-size:11px;
  color:#7890a8;letter-spacing:.03em;text-transform:uppercase;border-bottom:1px solid #2a3d56;
  cursor:pointer;user-select:none;white-space:nowrap;position:sticky;top:0}}
th:hover{{color:#dce6f0}}
th .arr{{margin-left:3px;opacity:.35;font-size:10px}}
th.sorted .arr{{opacity:1;color:#00c9a7}}
td{{padding:7px 10px;border-bottom:1px solid #1f2e45;white-space:nowrap}}
tr:hover td{{background:#1f2e45}}
tr:last-child td{{border-bottom:none}}
.pos-badge{{display:inline-block;padding:1px 6px;border-radius:4px;font-size:10px;font-weight:600}}
.pos-GKP{{background:#1e3a6e;color:#93c5fd}}
.pos-DEF{{background:#064e3b;color:#6ee7b7}}
.pos-MID{{background:#78350f;color:#fcd34d}}
.pos-FWD{{background:#7f1d1d;color:#fca5a5}}
.status-badge{{display:inline-block;padding:1px 5px;border-radius:3px;font-size:9px;
  font-weight:600;background:#3a3000;color:#fcd34d}}
.status-inj{{background:#3a0000;color:#fca5a5}}
.form-bar{{display:flex;align-items:center;gap:5px}}
.form-val{{font-weight:600;min-width:26px}}
.bar-bg{{width:50px;height:5px;background:#2a3d56;border-radius:3px;overflow:hidden}}
.bar-fill{{height:100%;border-radius:3px}}
.fdr-pills{{display:flex;gap:2px}}
.pill{{width:30px;height:20px;border-radius:4px;font-size:9px;font-weight:700;
  display:flex;align-items:center;justify-content:center;flex-direction:column;
  line-height:1;gap:1px}}
.pill-easy{{background:#065f46;color:#6ee7b7}}
.pill-medium{{background:#78350f;color:#fcd34d}}
.pill-hard{{background:#7f1d1d;color:#fca5a5}}
.pill-brutal{{background:#4c0519;color:#fda4af}}
.pill-unknown{{background:#2a3d56;color:#7890a8}}
.pill-blank{{background:#1f2e45;color:#4a5f78}}
.diff-label{{font-size:8px;opacity:.8}}
.gw-slot{{display:flex;align-items:center;gap:2px}}
.gw-slot.gw-double{{background:#2a2000;border-radius:5px;padding:1px 3px;outline:1px solid #78350f}}
.dgw-badge{{font-size:7px;font-weight:700;color:#fcd34d;align-self:flex-start;line-height:1.2;margin-left:1px}}
.legend{{display:flex;gap:16px;padding:10px 20px;font-size:11px;color:#7890a8;
  background:#19253a;border-bottom:1px solid #2a3d56;flex-wrap:wrap}}
.legend-item{{display:flex;align-items:center;gap:5px}}
.legend-dot{{width:10px;height:10px;border-radius:2px}}
.footer{{padding:12px 20px;font-size:11px;color:#4a5f78;background:#19253a;
  border-top:1px solid #2a3d56;margin-top:auto}}
.diff-mode-note{{font-size:11px;color:#7890a8;padding:6px 20px;background:#141f30;
  border-bottom:1px solid #2a3d56}}
.na{{color:#4a5f78}}
.sort-note{{font-size:11px;color:#7890a8;padding:6px 20px 0}}
/* Section header row */
.sec-row th{{padding:3px 6px;font-size:10px;border-bottom:none}}
.sec-hdr{{cursor:pointer;user-select:none;white-space:nowrap;border-radius:4px 4px 0 0;position:sticky;top:0}}
.sec-expanded{{background:#0f1e33;color:#00c9a7;font-weight:600;text-align:left;padding:4px 10px;letter-spacing:.04em;text-transform:uppercase}}
.sec-collapsed{{background:#141f30;color:#4a5f78;text-align:center;width:22px;padding:4px 6px}}
.sec-ph{{background:#19253a;border-bottom:1px solid #1f2e45}}
/* xFPL bar */
.xfpl-wrap{{display:flex;align-items:center;gap:6px}}
.xfpl-val{{font-weight:600;min-width:34px;color:#00c9a7}}
/* Difficulty mode toggle */
.diff-toggle{{margin-left:5px;padding:1px 5px;border-radius:3px;font-size:9px;font-weight:700;
  background:#1f2e45;color:#00c9a7;border:1px solid #00c9a7;cursor:pointer;
  letter-spacing:.03em;vertical-align:middle;transition:all .15s}}
.diff-toggle:hover{{background:#00c9a7;color:#0f1623}}
/* Team strength badge — wider pill, high=green (inverted from fixture difficulty) */
.str-badge{{display:inline-block;padding:3px 12px;border-radius:6px;font-size:13px;
  font-weight:700;min-width:48px;text-align:center}}
/* Teams tab toolbar hint */
.team-hint{{font-size:11px;color:#7890a8;flex:1}}
/* Chart tab */
.chart-panel{{padding:20px;background:#0f1623;min-height:calc(100vh - 120px)}}
.chart-search-wrap{{position:relative;display:inline-block;width:320px}}
.chart-search-wrap input{{width:100%;padding:8px 12px;border:1px solid #2a3d56;
  border-radius:8px;font-size:13px;outline:none;background:#19253a;color:#dce6f0}}
.chart-search-wrap input:focus{{border-color:#00c9a7}}
.chart-dropdown{{position:absolute;top:100%;left:0;right:0;background:#19253a;
  border:1px solid #2a3d56;border-top:none;border-radius:0 0 8px 8px;
  max-height:260px;overflow-y:auto;z-index:100;display:none;
  box-shadow:0 4px 12px rgba(0,0,0,.4)}}
.dd-item{{padding:8px 12px;cursor:pointer;display:flex;align-items:center;gap:8px;
  font-size:12.5px;border-bottom:1px solid #1f2e45}}
.dd-item:last-child{{border-bottom:none}}
.dd-item:hover{{background:#1f2e45}}
.dd-player{{flex:1}}
.dd-meta{{font-size:11px;color:#7890a8}}
.chart-canvas-wrap{{position:relative;background:#19253a;border-radius:8px;
  border:1px solid #2a3d56;margin-top:16px;padding:16px;overflow:hidden}}
canvas#chart-canvas{{display:block;width:100%}}
.chart-tooltip{{position:absolute;background:#0f1623;color:#dce6f0;padding:8px 10px;
  border-radius:6px;font-size:12px;pointer-events:none;white-space:nowrap;
  line-height:1.5;z-index:10;border:1px solid #2a3d56}}
.chart-empty{{color:#7890a8;font-size:13px;padding:40px;text-align:center}}
.chart-header{{display:flex;align-items:baseline;gap:12px;margin-bottom:4px}}
.chart-title{{font-size:15px;font-weight:600;color:#fff}}
.chart-subtitle{{font-size:12px;color:#7890a8}}
/* My Team tab */
@media (max-width:600px){{
  .tab-bar{{padding:0 4px}}
  .tab-btn{{flex:1 1 auto;padding:10px 4px;font-size:12px;white-space:nowrap}}
}}
.mt{{padding:14px;max-width:1180px;margin:0 auto}}
.mt-summary{{font-size:15px;font-weight:600;color:#fff;line-height:1.4}}
.mt-note{{font-size:12px;color:#9fb3c8;line-height:1.5;margin-top:4px}}
.mt-msg{{background:#19253a;border:1px solid #2a3d56;border-radius:8px;padding:20px;line-height:1.5}}
.mt-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr));
  gap:12px;margin-top:14px;align-items:start}}
.mt-card{{background:#19253a;border:1px solid #2a3d56;border-radius:8px;padding:12px;min-width:0}}
.mt-head{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.mt-name{{font-size:15px;font-weight:600;color:#fff}}
.mt-meta{{font-size:12px;color:#9fb3c8}}
.mt-verdict{{margin-left:auto;padding:3px 9px;border-radius:6px;font-size:12px;font-weight:700}}
.mt-v-bad{{background:#7f1d1d;color:#fca5a5}}
.mt-v-warn{{background:#78350f;color:#fcd34d}}
.mt-v-info{{background:#1e3a6e;color:#93c5fd}}
.mt-v-good{{background:#065f46;color:#6ee7b7}}
.mt-v-none{{background:#2a3d56;color:#dce6f0}}
.mt-reason{{margin:8px 0;line-height:1.45}}
.mt-est{{font-size:11px;color:#fcd34d;line-height:1.4;margin-bottom:6px}}
.mt-card table{{background:none;border:none;font-size:12px}}
.mt-card th,.mt-card tr:hover th{{background:none;position:static;cursor:default;padding:4px;font-size:10px;
  color:#9fb3c8;text-align:right;text-transform:none;letter-spacing:0;white-space:normal;vertical-align:bottom}}
.mt-card td,.mt-card tr:hover td{{background:none;padding:5px 4px;text-align:right;font-variant-numeric:tabular-nums}}
.mt-card th:first-child,.mt-card td:first-child{{text-align:left;white-space:normal}}
.mt-card td b{{color:#fff}}
.mt-facts{{font-size:12px;color:#9fb3c8;margin:8px 0;line-height:1.5}}
.mt-facts b{{color:#fff}}
.mt-chart{{display:block;width:100%;height:auto}}
.mt-legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:11px;color:#9fb3c8;margin-top:8px}}
.mt-legend span{{display:inline-flex;align-items:center;gap:4px}}
.mt-sub{{font-size:11px;color:#9fb3c8;margin:10px 0 4px}}
.mt-fix{{display:flex;flex-wrap:wrap;gap:3px}}
.mt-fix .pill{{width:34px;height:24px}}
.mt-card details{{border-top:1px solid #2a3d56;margin-top:10px}}
.mt-card details + details{{margin-top:0}}
.mt-card summary{{cursor:pointer;padding:11px 0;color:#00c9a7;font-size:12.5px;font-weight:600}}
</style>
</head>
<body>

<header>
  <h1>FPL Dashboard</h1>
  <div style="font-size:12px;color:#7890a8">Custom fixture difficulty · FPL API data</div>
  <div class="meta">Generated {generated_at}</div>
</header>

<div class="tab-bar">
  <button class="tab-btn active" onclick="setMainTab('players',this)">Players</button>
  <button class="tab-btn" onclick="setMainTab('chart',this)">Player Chart</button>
  <button class="tab-btn" onclick="setMainTab('teams',this)">Teams</button>
  <button class="tab-btn" onclick="setMainTab('h2h',this)">Head-to-Head</button>
  <button class="tab-btn" onclick="setMainTab('myteam',this)">My Team</button>
</div>

<div id="tab-players">
<div class="toolbar">
  <div style="display:flex;gap:4px">
    <button class="pos-btn active" onclick="setPos('ALL')">All</button>
    <button class="pos-btn" onclick="setPos('GKP')">GKP</button>
    <button class="pos-btn" onclick="setPos('DEF')">DEF</button>
    <button class="pos-btn" onclick="setPos('MID')">MID</button>
    <button class="pos-btn" onclick="setPos('FWD')">FWD</button>
  </div>
  <input type="text" id="search" placeholder="Search player / team…" oninput="refresh()">
  <div class="filter-group">
    Max £<input type="number" id="max-price" min="3" max="20" step="0.1" value="20">m
    <button class="pos-btn" onclick="applyPrice()" style="padding:4px 8px">Apply</button>
  </div>
  <div class="filter-group">
    Min apps (L5):
    <input type="number" id="min-apps" min="0" max="5" step="1" value="0">
    <button class="pos-btn" onclick="refresh()" style="padding:4px 8px">Apply</button>
  </div>
  <div class="count" id="count"></div>
</div>


<div class="wrap">
  <table id="main-table">
    <thead id="thead"></thead>
    <tbody id="tbody"></tbody>
  </table>
</div>

</div><!-- /tab-players -->

<div id="tab-chart" style="display:none">
  <div class="chart-panel">
    <div class="chart-search-wrap">
      <input type="text" id="chart-search" placeholder="Search player or team…"
             oninput="filterChartPlayers()" autocomplete="off">
      <div id="chart-dropdown" class="chart-dropdown"></div>
    </div>

    <div id="chart-body">
      <div class="chart-empty">Select a player above to view their xFPL over the season.</div>
    </div>
  </div>
</div><!-- /tab-chart -->

<div id="tab-teams" style="display:none">
  <div class="toolbar">
    <div style="display:flex;gap:4px">
      <button class="pos-btn active" id="tatk-btn" onclick="setTeamMode('attacking',this)">ATK View</button>
      <button class="pos-btn" id="tdef-btn" onclick="setTeamMode('defensive',this)">DEF View</button>
    </div>
    <span class="team-hint" id="team-hint"></span>
    <div class="count" id="team-count"></div>
  </div>
  <div class="wrap">
    <table id="team-table">
      <thead id="team-thead"></thead>
      <tbody id="team-tbody"></tbody>
    </table>
  </div>
</div><!-- /tab-teams -->

<div id="tab-h2h" style="display:none">
  <div class="toolbar">
    <div style="display:flex;gap:4px;align-items:center">
      <span style="font-size:12px;color:#7890a8;margin-right:4px">GW:</span>
      <div id="h2h-gw-btns" style="display:flex;gap:4px"></div>
    </div>
    <div class="count" id="h2h-count"></div>
  </div>
  <div class="wrap">
    <table id="h2h-table">
      <thead id="h2h-thead"></thead>
      <tbody id="h2h-tbody"></tbody>
    </table>
  </div>
</div><!-- /tab-h2h -->

<div id="tab-myteam" style="display:none">
  <div class="mt" id="mt-body"></div>
</div><!-- /tab-myteam -->

<div class="footer">
  Data: FPL API (players, fixtures, per-GW xG/xA/xGC) ·
  L5/G columns = last-5-GW totals ÷ L5 appearances · Fixture difficulty = last 10 PL games, min-max normalised 0–100.
  <br>Attacking difficulty (MID/FWD) based on opponent xGC/game · Defensive difficulty (GKP/DEF) based on opponent xG/game.
</div>

<script>
const ALL_PLAYERS = {players_json};

let state = {{
  pos: 'ALL',
  search: '',
  maxPrice: 20,
  sortCol: 'xfpl',
  sortDir: -1,
  page: 0,
  minApps: 0,
}};
const PAGE = 50;

const STATUS_LABEL  = {json.dumps(STATUS_LABELS)};
const BAND_CLASS    = {{easy:'pill-easy',medium:'pill-medium',hard:'pill-hard',brutal:'pill-brutal',unknown:'pill-unknown'}};
const DIFF_DEFAULTS = {{ALL:'attacking',GKP:'defensive',DEF:'defensive',MID:'attacking',FWD:'attacking'}};
let diffMode = 'attacking';

function toggleDiffMode() {{
  diffMode = diffMode === 'attacking' ? 'defensive' : 'attacking';
  refresh();
}}

// Section definitions
const SECTION_LABELS = {{
  details:'Player Details', playing:'Playing Time', fplpts:'FPL Points',
  attacking:'Attacking', defensive:'Defensive', bonus:'Bonus', fixtures:'Fixtures'
}};
const sectionCollapsed = {{
  details:false, playing:false, fplpts:false,
  attacking:false, defensive:false, bonus:false, fixtures:false
}};

// col key -> [label, section]
const COL_DEFS = {{
  web_name:         ['Player',    'details'],
  position:         ['Pos',       'details'],
  team_short:       ['Team',      'details'],
  price:            ['£',         'details'],
  selected_by_percent: ['Sel%',   'details'],
  matches_l5:       ['Apps',      'playing'],
  avg_mins_l5:      ['Avg Mins',  'playing'],
  pts_pg:           ['Pts/G',     'fplpts'],
  xfpl:             ['xFPL',      'fplpts'],
  ga_l5:            ['G/A',       'attacking'],
  xgi_l5_pg:        ['xGI/G',     'attacking'],
  goals_l5:         ['Gls',       'attacking'],
  xg_l5_pg:         ['xG/G',      'attacking'],
  assists_l5:       ['Ast',       'attacking'],
  xa_l5_pg:         ['xA/G',      'attacking'],
  cs_l5:            ['CS',        'defensive'],
  xcs_l5_pg:        ['xCS/G',     'defensive'],
  saves_l5_pg:      ['Sv/G',      'defensive'],
  dc_pts_l5_pg:     ['DC/G',      'defensive'],
  bonus_l5_pg:      ['Bon/G',     'bonus'],
  _fix:             ['Next 5',    'fixtures'],
}};

// Columns per positional view (in display order)
const POS_COLS = {{
  ALL: ['web_name','position','team_short','price','selected_by_percent','matches_l5','avg_mins_l5','pts_pg','xfpl','ga_l5','xgi_l5_pg','cs_l5','xcs_l5_pg','dc_pts_l5_pg','bonus_l5_pg','_fix'],
  GKP: ['web_name','position','team_short','price','selected_by_percent','matches_l5','avg_mins_l5','pts_pg','xfpl','cs_l5','xcs_l5_pg','saves_l5_pg','bonus_l5_pg','_fix'],
  DEF: ['web_name','position','team_short','price','selected_by_percent','matches_l5','avg_mins_l5','pts_pg','xfpl','ga_l5','xgi_l5_pg','cs_l5','xcs_l5_pg','dc_pts_l5_pg','bonus_l5_pg','_fix'],
  MID: ['web_name','position','team_short','price','selected_by_percent','matches_l5','avg_mins_l5','pts_pg','xfpl','goals_l5','xg_l5_pg','assists_l5','xa_l5_pg','cs_l5','xcs_l5_pg','dc_pts_l5_pg','bonus_l5_pg','_fix'],
  FWD: ['web_name','position','team_short','price','selected_by_percent','matches_l5','avg_mins_l5','pts_pg','xfpl','goals_l5','xg_l5_pg','assists_l5','xa_l5_pg','bonus_l5_pg','_fix'],
}};

function getGroups() {{
  const cols = POS_COLS[state.pos] || POS_COLS.ALL;
  const groups = [];
  for (const col of cols) {{
    const section = COL_DEFS[col][1];
    const last = groups[groups.length - 1];
    if (last && last.section === section) last.cols.push(col);
    else groups.push({{ section, cols: [col] }});
  }}
  return groups;
}}

function toggleSection(id) {{
  sectionCollapsed[id] = !sectionCollapsed[id];
  state.page = 0;
  refresh();
}}

function renderCell(p, col) {{
  const na = '<span class="na">–</span>';
  const f1 = v => v != null ? v.toFixed(1) : na;
  const f2 = v => v != null ? v.toFixed(2) : na;
  const f3 = v => v != null ? v.toFixed(3) : na;
  const fi = v => v != null ? String(v) : na;
  switch (col) {{
    case 'web_name':
      return `<td style="font-weight:600">${{p.web_name}}${{statusBadge(p)}}</td>`;
    case 'position':
      return `<td><span class="pos-badge pos-${{p.position}}">${{p.position}}</span></td>`;
    case 'team_short':
      return `<td style="color:#666">${{p.team_short}}</td>`;
    case 'price':
      return `<td>£${{p.price.toFixed(1)}}</td>`;
    case 'selected_by_percent':
      return `<td>${{p.selected_by_percent.toFixed(1)}}%</td>`;
    case 'matches_l5':
      return `<td>${{fi(p.matches_l5)}}</td>`;
    case 'avg_mins_l5':
      return `<td>${{p.avg_mins_l5 != null ? Math.round(p.avg_mins_l5) : na}}</td>`;
    case 'pts_pg':
      return `<td>${{f1(p.pts_pg)}}</td>`;
    case 'xfpl': {{
      if (p.xfpl == null) return `<td>${{na}}</td>`;
      const bw = Math.min(100, (p.xfpl / 8) * 100);
      const bc = p.xfpl >= 6 ? '#00c9a7' : p.xfpl >= 4 ? '#f59e0b' : '#4a5f78';
      return `<td><div class="xfpl-wrap"><span class="xfpl-val">${{p.xfpl.toFixed(2)}}</span><div class="bar-bg"><div class="bar-fill" style="width:${{bw}}%;background:${{bc}}"></div></div></div></td>`;
    }}
    case 'ga_l5':       return `<td>${{fi(p.ga_l5)}}</td>`;
    case 'xgi_l5_pg':   return `<td>${{f2(p.xgi_l5_pg)}}</td>`;
    case 'goals_l5':    return `<td>${{fi(p.goals_l5)}}</td>`;
    case 'xg_l5_pg':    return `<td>${{f2(p.xg_l5_pg)}}</td>`;
    case 'assists_l5':  return `<td>${{fi(p.assists_l5)}}</td>`;
    case 'xa_l5_pg':    return `<td>${{f2(p.xa_l5_pg)}}</td>`;
    case 'cs_l5':       return `<td>${{fi(p.cs_l5)}}</td>`;
    case 'xcs_l5_pg':   return `<td>${{f2(p.xcs_l5_pg)}}</td>`;
    case 'saves_l5_pg': return `<td>${{f1(p.saves_l5_pg)}}</td>`;
    case 'dc_pts_l5_pg':return `<td>${{f2(p.dc_pts_l5_pg)}}</td>`;
    case 'bonus_l5_pg': return `<td>${{f2(p.bonus_l5_pg)}}</td>`;
    case '_fix':
      return `<td><div class="fdr-pills">${{Array.from({{length:5}},(_,i)=>slotHtml(p.fixtures[i])).join('')}}</div></td>`;
    default: return '<td>–</td>';
  }}
}}


function filtered() {{
  const q = state.search.toLowerCase();
  return ALL_PLAYERS.filter(p => {{
    if (state.pos !== 'ALL' && p.position !== state.pos) return false;
    if (p.price > state.maxPrice) return false;
    if (p.matches_l5 < state.minApps) return false;
    if (q && !p.web_name.toLowerCase().includes(q) && !p.team_short.toLowerCase().includes(q)) return false;
    return true;
  }}).sort((a, b) => {{
    let av = a[state.sortCol], bv = b[state.sortCol];
    if (av === null || av === undefined) av = -Infinity;
    if (bv === null || bv === undefined) bv = -Infinity;
    if (typeof av === 'string') return state.sortDir * av.localeCompare(bv);
    return state.sortDir * (av - bv);
  }});
}}

function fixPillHtml(fix, gw) {{
  const idx  = diffMode === 'attacking' ? fix.atk_difficulty_index : fix.def_difficulty_index;
  const band = (diffMode === 'attacking' ? fix.atk_difficulty_band : fix.def_difficulty_band) || 'unknown';
  const cls   = BAND_CLASS[band] || 'pill-unknown';
  const label = idx !== null && idx !== undefined ? Math.round(idx) : '?';
  const name  = fix.home ? fix.opponent_short.toUpperCase() : fix.opponent_short.toLowerCase();
  return `<span class="pill ${{cls}}" title="GW${{gw}}: ${{fix.opponent_short}} (${{fix.home?'H':'A'}}) · ${{diffMode}} difficulty · index ${{label}}">
    <span>${{name}}</span>
    <span class="diff-label">${{label}}</span>
  </span>`;
}}

function slotHtml(slot) {{
  if (!slot) return '<span class="pill pill-blank">–</span>';
  if (slot.is_blank) {{
    return `<div class="gw-slot" title="GW${{slot.gw}}: Blank Gameweek — no fixture"><span class="pill pill-blank"><span>–</span><span class="diff-label">BGW</span></span></div>`;
  }}
  const pills = slot.fixtures.map(fix => fixPillHtml(fix, slot.gw)).join('');
  if (slot.is_double) {{
    return `<div class="gw-slot gw-double" title="GW${{slot.gw}}: Double Gameweek">${{pills}}<span class="dgw-badge">2×</span></div>`;
  }}
  return `<div class="gw-slot">${{pills}}</div>`;
}}

function statusBadge(p) {{
  if (!p.status || p.status === 'a') return '';
  const label = STATUS_LABEL[p.status] || p.status;
  const isCrit = ['i','s'].includes(p.status);
  return ` <span class="status-badge${{isCrit?' status-inj':''}}">${{label}}</span>`;
}}

function render(players, page) {{
  const groups = getGroups();

  // Section header row
  const secRow = groups.map(g => {{
    const collapsed = sectionCollapsed[g.section];
    const label = SECTION_LABELS[g.section] || g.section;
    if (collapsed)
      return `<th class="sec-hdr sec-collapsed" onclick="toggleSection('${{g.section}}')" title="Expand ${{label}}">▶</th>`;
    return `<th class="sec-hdr sec-expanded" colspan="${{g.cols.length}}" onclick="toggleSection('${{g.section}}')">▼ ${{label}}</th>`;
  }}).join('');

  // Column header row
  const colRow = groups.flatMap(g => {{
    if (sectionCollapsed[g.section]) return ['<th class="sec-ph"></th>'];
    return g.cols.map(col => {{
      if (col === '_fix') {{
        const modeLabel = diffMode === 'attacking' ? 'ATK' : 'DEF';
        return `<th>Next 5 <span class="diff-toggle" onclick="event.stopPropagation();toggleDiffMode()" title="Toggle attacking / defensive difficulty">${{modeLabel}} ⇌</span></th>`;
      }}
      const [label] = COL_DEFS[col];
      const sorted = state.sortCol === col;
      const arr = sorted ? (state.sortDir > 0 ? '↑' : '↓') : '↕';
      return `<th class="${{sorted ? 'sorted' : ''}}" onclick="setSort('${{col}}')">${{label}} <span class="arr">${{arr}}</span></th>`;
    }});
  }}).join('');

  const rows = players.slice(page * PAGE, (page + 1) * PAGE).map(p => {{
    const cells = groups.flatMap(g => {{
      if (sectionCollapsed[g.section]) return ['<td class="sec-ph"></td>'];
      return g.cols.map(col => renderCell(p, col));
    }});
    return `<tr>${{cells.join('')}}</tr>`;
  }}).join('');

  document.getElementById('thead').innerHTML = `<tr class="sec-row">${{secRow}}</tr><tr>${{colRow}}</tr>`;
  document.getElementById('tbody').innerHTML = rows;
}}

function renderPagination(total, page) {{
  const pages = Math.ceil(total / PAGE);
  const existing = document.getElementById('pagination');
  if (existing) existing.remove();
  if (pages <= 1) return;
  const div = document.createElement('div');
  div.id = 'pagination';
  div.style.cssText = 'display:flex;gap:8px;align-items:center;padding:10px 20px;background:#fff;border-top:1px solid #e0dfd8;font-size:12px;color:#666';
  div.innerHTML = `
    <button class="pos-btn" onclick="setPage(${{page - 1}})" ${{page === 0 ? 'disabled' : ''}}>← Prev</button>
    <button class="pos-btn" onclick="setPage(${{page + 1}})" ${{page >= pages - 1 ? 'disabled' : ''}}>Next →</button>
    <span>Page ${{page + 1}} of ${{pages}} · ${{total}} players</span>`;
  document.querySelector('.footer').before(div);
}}

function refresh() {{
  state.search   = document.getElementById('search').value;
  state.minApps  = parseInt(document.getElementById('min-apps').value) || 0;
  const data     = filtered();
  const page     = state.page;
  document.getElementById('count').textContent = data.length + ' players';
  render(data, page);
  renderPagination(data.length, page);
}}

function setSort(col) {{
  if (state.sortCol === col) state.sortDir *= -1;
  else {{ state.sortCol = col; state.sortDir = -1; }}
  state.page = 0;
  refresh();
}}

function setPos(pos) {{
  state.pos = pos;
  state.page = 0;
  diffMode = DIFF_DEFAULTS[pos] || 'attacking';
  document.querySelectorAll('.pos-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
  refresh();
}}

function applyPrice() {{
  state.maxPrice = parseFloat(document.getElementById('max-price').value) || 20;
  state.page     = 0;
  refresh();
}}

function setPage(p) {{
  if (p < 0) return;
  state.page = p;
  refresh();
}}

// Pre-compute per-game derived fields for sorting + display
ALL_PLAYERS.forEach(p => {{
  const m5 = p.matches_l5 || null;
  p.pts_pg       = m5 && p.total_pts_l5 != null  ? p.total_pts_l5 / m5               : null;
  p.xg_l5_pg     = m5 && p.xg_fpl_l5   != null  ? p.xg_fpl_l5   / m5               : null;
  p.xa_l5_pg     = m5 && p.xa_fpl_l5   != null  ? p.xa_fpl_l5   / m5               : null;
  p.xgi_l5_pg    = m5 && p.xg_fpl_l5   != null  ? (p.xg_fpl_l5 + p.xa_fpl_l5) / m5 : null;
  p.ga_l5        = (p.goals_l5 ?? 0) + (p.assists_l5 ?? 0);
  p.saves_l5_pg  = m5 && p.saves_l5    != null  ? p.saves_l5    / m5               : null;
  p.dc_pts_l5_pg = m5 && p.dc_pts_l5   != null  ? p.dc_pts_l5   / m5               : null;
  p.bonus_l5_pg  = m5 && p.bonus_l5    != null  ? p.bonus_l5    / m5               : null;
  // xcs_l5_pg computed in merge.py
}});

// -----------------------------------------------------------------------
// Teams tab
// -----------------------------------------------------------------------
const ALL_TEAMS = {teams_json};

const teamState = {{
  mode:    'attacking',   // 'attacking' | 'defensive'
  sortCol: 'own_index',
  sortDir: -1,
}};

function setTeamMode(mode, btn) {{
  teamState.mode    = mode;
  teamState.sortCol = 'own_index';
  teamState.sortDir = -1;
  document.querySelectorAll('#tab-teams .pos-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderTeamTab();
}}

function setTeamSort(col) {{
  if (teamState.sortCol === col) {{
    teamState.sortDir *= -1;
  }} else {{
    teamState.sortCol = col;
    // xGC/G: lower is better, so ascending by default
    teamState.sortDir = (col === 'raw_stat' && teamState.mode === 'defensive') ? 1 : -1;
  }}
  renderTeamTab();
}}

function strengthBandClass(idx) {{
  if (idx == null) return 'pill-unknown';
  if (idx >= 76)   return 'pill-easy';    // strong (green)
  if (idx >= 56)   return 'pill-medium';  // decent (amber)
  if (idx >= 31)   return 'pill-hard';    // below avg (orange-red)
  return 'pill-brutal';                   // weak (dark red)
}}

function teamFixPillHtml(fix, gw) {{
  const isAtk = teamState.mode === 'attacking';
  const idx   = isAtk ? fix.atk_difficulty_index : fix.def_difficulty_index;
  const band  = (isAtk ? fix.atk_difficulty_band  : fix.def_difficulty_band) || 'unknown';
  const cls   = BAND_CLASS[band] || 'pill-unknown';
  const label = idx != null ? Math.round(idx) : '?';
  const name  = fix.home ? fix.opponent_short.toUpperCase() : fix.opponent_short.toLowerCase();
  return `<span class="pill ${{cls}}" title="GW${{gw}}: ${{fix.opponent_short}} (${{fix.home?'H':'A'}}) · difficulty ${{label}}">
    <span>${{name}}</span>
    <span class="diff-label">${{label}}</span>
  </span>`;
}}

function teamSlotHtml(slot) {{
  if (!slot) return '<span class="pill pill-blank">–</span>';
  if (slot.is_blank) {{
    return `<div class="gw-slot" title="GW${{slot.gw}}: Blank Gameweek"><span class="pill pill-blank"><span>–</span><span class="diff-label">BGW</span></span></div>`;
  }}
  const pills = slot.fixtures.map(fix => teamFixPillHtml(fix, slot.gw)).join('');
  if (slot.is_double) {{
    return `<div class="gw-slot gw-double" title="GW${{slot.gw}}: Double GW">${{pills}}<span class="dgw-badge">2×</span></div>`;
  }}
  return `<div class="gw-slot">${{pills}}</div>`;
}}

function renderTeamTab() {{
  const isAtk     = teamState.mode === 'attacking';
  const idxLabel  = isAtk ? 'ATK Strength' : 'DEF Strength';
  const statLabel = isAtk ? 'xG/G' : 'xGC/G';
  const hintText  = isAtk
    ? 'ATK strength = own xG/game (0=weak · 100=strong) · Fixture colour = opponent defensive strength'
    : 'DEF strength = own xGC/game inverted (0=leaky · 100=solid) · Fixture colour = opponent attacking threat';

  document.getElementById('team-hint').textContent = hintText;

  const teams = ALL_TEAMS.map(t => ({{
    ...t,
    own_index: isAtk ? t.atk_index : t.def_index,
    raw_stat:  isAtk ? t.xg_pg    : t.xgc_pg,
  }})).sort((a, b) => {{
    let av = a[teamState.sortCol], bv = b[teamState.sortCol];
    if (av == null) av = teamState.sortDir > 0 ?  Infinity : -Infinity;
    if (bv == null) bv = teamState.sortDir > 0 ?  Infinity : -Infinity;
    if (typeof av === 'string') return teamState.sortDir * av.localeCompare(bv);
    return teamState.sortDir * (av - bv);
  }});

  function sarr(col) {{
    if (teamState.sortCol !== col) return ' <span class="arr">↕</span>';
    return ` <span class="arr" style="opacity:1;color:#00c9a7">${{teamState.sortDir > 0 ? '↑' : '↓'}}</span>`;
  }}

  const header = `<tr>
    <th onclick="setTeamSort('team_name')">Team${{sarr('team_name')}}</th>
    <th onclick="setTeamSort('own_index')">${{idxLabel}}${{sarr('own_index')}}</th>
    <th onclick="setTeamSort('raw_stat')">${{statLabel}}${{sarr('raw_stat')}}</th>
    <th>Next 5 Fixtures</th>
  </tr>`;

  const na = '<span class="na">–</span>';
  const rows = teams.map(t => {{
    const cls    = strengthBandClass(t.own_index);
    const idxNum = t.own_index != null ? Math.round(t.own_index) : null;
    const rawNum = t.raw_stat  != null ? t.raw_stat.toFixed(2)   : null;
    const fixHtml = t.fixtures.slice(0, 5).map(s => teamSlotHtml(s)).join('');
    return `<tr>
      <td style="font-weight:600">${{t.team_name}}</td>
      <td><span class="str-badge ${{cls}}">${{idxNum != null ? idxNum : '–'}}</span></td>
      <td style="color:#aaa">${{rawNum ?? na}}</td>
      <td><div class="fdr-pills">${{fixHtml}}</div></td>
    </tr>`;
  }}).join('');

  document.getElementById('team-thead').innerHTML = header;
  document.getElementById('team-tbody').innerHTML = rows;
  document.getElementById('team-count').textContent = teams.length + ' teams';
}}

// -----------------------------------------------------------------------
// Head-to-Head tab
// -----------------------------------------------------------------------
const h2hState = {{
  selectedGW: null,
  gws:        [],
  sortCol:    'total',
  sortDir:    -1,
}};

function initH2H() {{
  // Collect and sort unique GW numbers from all team fixture slots
  const gwSet = new Set();
  ALL_TEAMS.forEach(t => t.fixtures.forEach(s => gwSet.add(s.gw)));
  h2hState.gws = Array.from(gwSet).sort((a, b) => a - b);
  if (h2hState.selectedGW === null) h2hState.selectedGW = h2hState.gws[0] || null;

  // Build GW buttons
  const container = document.getElementById('h2h-gw-btns');
  container.innerHTML = h2hState.gws.map(gw =>
    `<button class="pos-btn${{gw === h2hState.selectedGW ? ' active' : ''}}"
       onclick="setH2HGW(${{gw}}, this)">GW${{gw}}</button>`
  ).join('');

  renderH2H();
}}

function setH2HGW(gw, btn) {{
  h2hState.selectedGW = gw;
  document.querySelectorAll('#h2h-gw-btns .pos-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderH2H();
}}

function setH2HSort(col) {{
  if (h2hState.sortCol === col) {{
    h2hState.sortDir *= -1;
  }} else {{
    h2hState.sortCol = col;
    h2hState.sortDir = (col === 'team_name' || col === 'opp_name') ? 1 : -1;
  }}
  renderH2H();
}}

function getH2HRows(gw) {{
  const teamMap = {{}};
  ALL_TEAMS.forEach(t => teamMap[t.team_id] = t);

  const rows = [];
  const seen = new Set();

  ALL_TEAMS.forEach(team => {{
    const slot = team.fixtures.find(s => s.gw === gw);
    if (!slot || slot.is_blank) return;

    slot.fixtures.forEach(fix => {{
      if (!fix.home) return;  // deduplicate: only process from home team's side
      const away = teamMap[fix.opponent];
      if (!away) return;

      const key = `${{team.team_id}}-${{away.team_id}}`;
      if (seen.has(key)) return;
      seen.add(key);

      const hAtk = (team.atk_index ?? 50) - (away.def_index ?? 50);
      const hDef = (team.def_index ?? 50) - (away.atk_index ?? 50);
      const hTot = hAtk + hDef;

      rows.push({{ team_name: team.team_name, opp_name: away.team_name, is_home: true,  atk_diff: hAtk,  def_diff: hDef,  total: hTot  }});
      rows.push({{ team_name: away.team_name, opp_name: team.team_name, is_home: false, atk_diff: -hAtk, def_diff: -hDef, total: -hTot }});
    }});
  }});

  return rows;
}}

function renderH2H() {{
  const gw = h2hState.selectedGW;
  if (!gw) {{
    document.getElementById('h2h-tbody').innerHTML =
      '<tr><td colspan="6" style="text-align:center;color:#7890a8;padding:20px">No fixture data — run the full pipeline first.</td></tr>';
    document.getElementById('h2h-count').textContent = '';
    return;
  }}

  const rows = getH2HRows(gw).sort((a, b) => {{
    let av = a[h2hState.sortCol], bv = b[h2hState.sortCol];
    if (typeof av === 'boolean') {{ av = av ? 1 : 0; bv = bv ? 1 : 0; }}
    if (typeof av === 'string') return h2hState.sortDir * av.localeCompare(bv);
    return h2hState.sortDir * (av - bv);
  }});

  function sarr(col) {{
    if (h2hState.sortCol !== col) return ' <span class="arr">↕</span>';
    return ` <span class="arr" style="opacity:1;color:#00c9a7">${{h2hState.sortDir > 0 ? '↑' : '↓'}}</span>`;
  }}

  const header = `<tr>
    <th onclick="setH2HSort('team_name')">Team${{sarr('team_name')}}</th>
    <th onclick="setH2HSort('is_home')">H/A${{sarr('is_home')}}</th>
    <th onclick="setH2HSort('opp_name')">Opponent${{sarr('opp_name')}}</th>
    <th onclick="setH2HSort('atk_diff')" style="text-align:right">ATK Diff${{sarr('atk_diff')}}</th>
    <th onclick="setH2HSort('def_diff')" style="text-align:right">DEF Diff${{sarr('def_diff')}}</th>
    <th onclick="setH2HSort('total')"    style="text-align:right">Total Diff${{sarr('total')}}</th>
  </tr>`;

  // Colour helpers
  function diffClr(v, strong, mild) {{
    if (Math.abs(v) <= 10) return 'color:#7890a8';
    if (v > 0) return v >= strong ? 'color:#6ee7b7;font-weight:600' : 'color:#a7f3d0';
    return v <= -strong ? 'color:#fca5a5;font-weight:600' : 'color:#fca5a5;opacity:.75';
  }}
  function fmt(v) {{ return (v >= 0 ? '+' : '') + Math.round(v); }}

  const tbody = rows.map(r => {{
    const ha = r.is_home
      ? '<span class="pos-badge" style="background:#1e3a6e;color:#93c5fd;font-size:10px">H</span>'
      : '<span class="pos-badge" style="background:#19253a;color:#7890a8;font-size:10px">A</span>';
    return `<tr>
      <td style="font-weight:600">${{r.team_name}}</td>
      <td>${{ha}}</td>
      <td style="color:#7890a8">${{r.opp_name}}</td>
      <td style="text-align:right;${{diffClr(r.atk_diff, 45, 15)}}">${{fmt(r.atk_diff)}}</td>
      <td style="text-align:right;${{diffClr(r.def_diff, 45, 15)}}">${{fmt(r.def_diff)}}</td>
      <td style="text-align:right;${{diffClr(r.total, 90, 30)}};font-size:13px">${{fmt(r.total)}}</td>
    </tr>`;
  }}).join('');

  document.getElementById('h2h-thead').innerHTML = header;
  document.getElementById('h2h-tbody').innerHTML  = tbody;
  document.getElementById('h2h-count').textContent = (rows.length / 2) + ' fixtures';
}}

// -----------------------------------------------------------------------
// My Team tab (all numbers come ready-made from my_team.py)
// -----------------------------------------------------------------------
const MY_TEAM = {my_team_json};
const MT_CLASS = {{
  'Review':'mt-v-bad', 'Availability':'mt-v-bad', 'Watch':'mt-v-warn', 'Running hot':'mt-v-warn',
  'Unlucky, hold':'mt-v-info', 'Keep':'mt-v-good', 'Not enough data':'mt-v-none',
}};
const mtEsc = s => String(s ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const mtNum = v => v == null ? '–' : v.toFixed(1);

function mtFixtures(c) {{
  const isDef = c.position === 'GKP' || c.position === 'DEF';
  if (!c.fixtures.length) return '<span class="na">No fixtures available</span>';
  return c.fixtures.slice(0, 5).map(slot => {{
    if (slot.is_blank) return slotHtml(slot);
    const pills = slot.fixtures.map(f => {{
      const idx  = isDef ? f.def_difficulty_index : f.atk_difficulty_index;
      const band = isDef ? f.def_difficulty_band  : f.atk_difficulty_band;
      const name = f.home ? f.opponent_short.toUpperCase() : f.opponent_short.toLowerCase();
      return `<span class="pill ${{BAND_CLASS[band] || 'pill-unknown'}}" title="GW${{slot.gw}}"><span>${{mtEsc(name)}}</span>
        <span class="diff-label">${{idx == null ? '?' : Math.round(idx)}}</span></span>`;
    }}).join('');
    return slot.is_double
      ? `<div class="gw-slot gw-double">${{pills}}<span class="dgw-badge">2×</span></div>`
      : `<div class="gw-slot">${{pills}}</div>`;
  }}).join('');
}}

function mtChart(c) {{
  const W = 320, top = 12, base = 88, ms = c.matches, step = W / ms.length;
  const vals = ms.flatMap(m => [m.xfpl, m.points]).concat(c.match_bar ?? 0);
  const hi = Math.max(6, ...vals), lo = Math.min(0, ...vals);
  const y = v => top + (hi - v) / (hi - lo) * (base - top);
  const cols = ms.map((m, i) => {{
    const x = step * (i + .5), a = y(Math.max(0, m.xfpl)), b = y(Math.min(0, m.xfpl));
    const label = m.home ? m.opponent.toUpperCase() : m.opponent.toLowerCase();
    return `<rect x="${{x - 10}}" y="${{a}}" width="20" height="${{Math.max(0, b - a)}}" rx="3" fill="#00a98d"/>
      <circle cx="${{x}}" cy="${{y(m.points)}}" r="4.5" fill="#d98a06" stroke="#19253a" stroke-width="2"/>
      <text x="${{x}}" y="103" text-anchor="middle" fill="#dce6f0" font-size="10">${{mtEsc(label)}}</text>
      <text x="${{x}}" y="116" text-anchor="middle" fill="${{m.minutes ? '#9fb3c8' : '#fca5a5'}}" font-size="10">${{m.minutes ? m.minutes + "'" : 'missed'}}</text>`;
  }}).join('');
  const line = c.match_bar == null ? '' :
    `<line x1="0" x2="${{W}}" y1="${{y(c.match_bar)}}" y2="${{y(c.match_bar)}}" stroke="#dce6f0" stroke-width="1.5" stroke-dasharray="4 3"/>`;
  return `<div class="mt-legend">
      <span><svg width="10" height="10"><rect width="10" height="10" rx="2" fill="#00a98d"/></svg>xFPL</span>
      <span><svg width="10" height="10"><circle cx="5" cy="5" r="4" fill="#d98a06"/></svg>Points</span>
      ${{line ? '<span><svg width="16" height="10"><line x2="16" y1="5" y2="5" stroke="#dce6f0" stroke-width="1.5" stroke-dasharray="4 3"/></svg>Peer xFPL ' + mtNum(c.match_bar) + '</span>' : ''}}
    </div>
    <svg class="mt-chart" viewBox="0 0 ${{W}} 120" role="img" aria-label="xFPL and points in each match, oldest first; figures are in the match table below">
      <line x1="0" x2="${{W}}" y1="${{y(0)}}" y2="${{y(0)}}" stroke="#2a3d56"/>${{cols}}${{line}}</svg>`;
}}

function mtCard(c) {{
  const head = `<div class="mt-head"><span class="pos-badge pos-${{c.position}}">${{c.position}}</span>
    <span class="mt-name">${{mtEsc(c.name)}}</span>${{statusBadge(c)}}
    <span class="mt-meta">${{mtEsc(c.team)}} · £${{c.price.toFixed(1)}}m</span>
    <span class="mt-verdict ${{MT_CLASS[c.verdict]}}">${{c.verdict}}</span></div>
    <div class="mt-reason">${{mtEsc(c.reason)}}${{c.news ? '<br><span class="mt-meta">' + mtEsc(c.news) + '</span>' : ''}}</div>`;
  if (!c.matches) return `<div class="mt-card">${{head}}</div>`;

  const row = (label, avg, d) => `<tr><td>${{label}}</td><td><b>${{mtNum(avg)}}</b></td><td>${{mtNum(d.median)}}</td><td>${{mtNum(d.p75)}}</td><td>${{Math.round(d.pct)}}</td></tr>`;
  let compare = '';
  if (c.points) {{
    if (c.trend) compare += `<div class="mt-est">Estimate${{c.low_confidence ? ' (low confidence)' : ''}}: too few similarly priced regulars, so this uses the points-versus-price trend across ${{c.peer_total}} players. Percentiles are relative to price.${{c.low_confidence ? ' This price is outside the range of those players.' : ''}}</div>`;
    compare += `<table><thead><tr><th>Per match</th><th>Player</th><th>${{c.trend ? 'Trend' : 'Peer median'}}</th><th>Peer top 25%</th><th>Percentile</th></tr></thead>
      <tbody>${{row('Points', c.avg_points, c.points)}}${{row('xFPL', c.avg_xfpl, c.xfpl)}}</tbody></table>`;
  }}
  const facts = `<div class="mt-facts">${{c.below != null ? `xFPL below peers in <b>${{c.below}} of ${{c.n}}</b> · ` : ''}}Minutes <b>${{c.minutes_trend}}</b>, average ${{c.avg_mins}}</div>`;

  let swaps = '';
  if (c.replacements) {{
    swaps = `<div class="mt-sub">Possible replacements: xFPL over the next 5 gameweeks${{c.next5 != null ? ` (${{mtEsc(c.name)}}: ${{c.next5.toFixed(1)}})` : ''}}</div>` +
      (c.replacements.length ? `<table><thead><tr><th>Player</th><th>Price</th><th>xFPL</th><th>Gain</th></tr></thead><tbody>${{c.replacements.map(r =>
        `<tr><td><b>${{mtEsc(r.name)}}</b> ${{mtEsc(r.team)}}</td><td>£${{r.price.toFixed(1)}}m</td><td>${{r.next5.toFixed(1)}}</td><td>${{r.gain == null ? 'n/a' : '+' + r.gain.toFixed(1)}}</td></tr>`).join('')}}</tbody></table>
        <div class="mt-meta" style="margin-top:4px;line-height:1.4">Uses today's price plus £${{MY_TEAM.bank.toFixed(1)}}m bank. Your real selling price may be lower.</div>`
      : '<div class="mt-meta">No affordable player has a higher xFPL.</div>');
  }}
  const matches = c.n ? `<details><summary>Match by match</summary><table><thead><tr><th>Match</th><th>Mins</th><th>Points</th><th>xFPL</th></tr></thead><tbody>${{c.matches.map(m =>
      `<tr><td>GW${{m.gw}} ${{mtEsc(m.opponent)}} (${{m.home ? 'H' : 'A'}})</td><td>${{m.minutes}}</td><td>${{m.points}}</td><td>${{m.xfpl.toFixed(1)}}</td></tr>`).join('')}}</tbody></table></details>` : '';
  const peers = c.peers ? `<details><summary>${{c.trend ? `Players on the trend line${{c.peer_total > c.peers.length ? ` (closest ${{c.peers.length}} of ${{c.peer_total}})` : ''}}` : `Compared with ${{c.peers.length}} players`}}</summary>
    <table><thead><tr><th>Player</th><th>Price</th><th>Points</th><th>xFPL</th></tr></thead><tbody>${{c.peers.map(r =>
      `<tr><td>${{mtEsc(r.name)}} <span class="mt-meta">${{mtEsc(r.team)}}</span></td><td>£${{r.price.toFixed(1)}}m</td><td>${{r.points.toFixed(1)}}</td><td>${{r.xfpl.toFixed(1)}}</td></tr>`).join('')}}</tbody></table></details>` : '';
  return `<div class="mt-card">${{head}}${{compare}}${{facts}}${{c.n ? mtChart(c) : ''}}
    <div class="mt-sub">Next 5 gameweeks (${{['GKP','DEF'].includes(c.position) ? 'defensive' : 'attacking'}} difficulty, 100 = hardest)</div>
    <div class="mt-fix">${{mtFixtures(c)}}</div>${{swaps}}${{matches}}${{peers}}</div>`;
}}

function renderMyTeam() {{
  const el = document.getElementById('mt-body');
  if (!MY_TEAM.ok) {{
    el.innerHTML = `<div class="mt-msg"><b>My Team isn't available right now.</b><br>${{mtEsc(MY_TEAM.message)}} The other tabs are unaffected. Try running the build again later.</div>`;
    return;
  }}
  const counts = {{}};
  MY_TEAM.cards.forEach(c => counts[c.verdict] = (counts[c.verdict] || 0) + 1);
  el.innerHTML = `<div class="mt-summary">${{Object.entries(counts).map(([v, n]) => `${{n}} ${{v}}`).join(' · ')}}</div>
    <div class="mt-note">Squad from the GW${{MY_TEAM.gw}} deadline. Transfers made since then aren't included.${{MY_TEAM.free_hit_skipped ? ` Your GW${{MY_TEAM.current_gw}} Free Hit squad is ignored.` : ''}}</div>
    <div class="mt-note">Judged on each club's last ${{MY_TEAM.window}} matches, with recent ones counting more. xFPL here is what each performance deserved, so it differs from the forward-looking xFPL in the Players tab.</div>
    <div class="mt-grid">${{MY_TEAM.cards.map(mtCard).join('')}}</div>`;
}}

// -----------------------------------------------------------------------
// Tab switching
// -----------------------------------------------------------------------
function setMainTab(tab, btn) {{
  document.getElementById('tab-players').style.display = tab === 'players' ? '' : 'none';
  document.getElementById('tab-chart').style.display   = tab === 'chart'   ? '' : 'none';
  document.getElementById('tab-teams').style.display   = tab === 'teams'   ? '' : 'none';
  document.getElementById('tab-h2h').style.display     = tab === 'h2h'     ? '' : 'none';
  document.getElementById('tab-myteam').style.display  = tab === 'myteam'  ? '' : 'none';
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  if (tab === 'chart' && chartState.player) drawChart();
  if (tab === 'teams') renderTeamTab();
  if (tab === 'h2h')   initH2H();
  if (tab === 'myteam') renderMyTeam();
  const pager = document.getElementById('pagination');   // belongs to the Players tab
  if (pager) pager.style.display = tab === 'myteam' ? 'none' : 'flex';
}}

// -----------------------------------------------------------------------
// Player chart
// -----------------------------------------------------------------------
const chartState = {{ player: null, points: [] }};

function filterChartPlayers() {{
  const q  = document.getElementById('chart-search').value.toLowerCase().trim();
  const dd = document.getElementById('chart-dropdown');
  if (!q) {{ dd.style.display = 'none'; return; }}

  const hits = ALL_PLAYERS
    .filter(p => p.web_name.toLowerCase().includes(q) ||
                 p.team_short.toLowerCase().includes(q) ||
                 (p.first_name + ' ' + p.second_name).toLowerCase().includes(q))
    .slice(0, 25);

  if (!hits.length) {{ dd.style.display = 'none'; return; }}

  dd.innerHTML = hits.map(p =>
    `<div class="dd-item" onmousedown="pickChartPlayer(${{p.id}})">
       <span class="pos-badge pos-${{p.position}}">${{p.position}}</span>
       <span class="dd-player">${{p.web_name}}</span>
       <span class="dd-meta">${{p.team_short}}</span>
     </div>`
  ).join('');
  dd.style.display = 'block';
}}

function pickChartPlayer(id) {{
  const p = ALL_PLAYERS.find(x => x.id === id);
  if (!p) return;
  chartState.player = p;
  document.getElementById('chart-search').value = p.web_name + '  (' + p.team_short + ' · ' + p.position + ')';
  document.getElementById('chart-dropdown').style.display = 'none';
  buildChartDOM(p);
  drawChart();
}}

document.addEventListener('click', e => {{
  if (!e.target.closest('.chart-search-wrap'))
    document.getElementById('chart-dropdown').style.display = 'none';
}});

function buildChartDOM(player) {{
  const body = document.getElementById('chart-body');
  body.innerHTML = `
    <div class="chart-header" style="margin-top:16px">
      <span class="chart-title">${{player.web_name}}</span>
      <span class="pos-badge pos-${{player.position}}">${{player.position}}</span>
      <span class="chart-subtitle">${{player.team_short}} &middot; &pound;${{player.price.toFixed(1)}}m</span>
    </div>
    <div style="font-size:11px;color:#7890a8;margin-bottom:8px">
      xFPL per match · season to date · gaps = blank GW or did not play
    </div>
    <div class="chart-canvas-wrap" id="chart-wrap">
      <canvas id="chart-canvas"></canvas>
      <div id="chart-tooltip" class="chart-tooltip" style="display:none"></div>
    </div>`;
  document.getElementById('chart-canvas').addEventListener('mousemove', chartHover);
  document.getElementById('chart-canvas').addEventListener('mouseleave', () => {{
    document.getElementById('chart-tooltip').style.display = 'none';
  }});
}}

function drawChart() {{
  const player = chartState.player;
  const canvas = document.getElementById('chart-canvas');
  if (!player || !canvas) return;

  const wrap = document.getElementById('chart-wrap');
  const dpr  = window.devicePixelRatio || 1;
  const cssW = wrap.clientWidth - 32;  // subtract wrap padding
  const cssH = 380;
  canvas.style.width  = cssW + 'px';
  canvas.style.height = cssH + 'px';
  canvas.width  = cssW * dpr;
  canvas.height = cssH * dpr;

  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  const W = cssW, H = cssH;
  const pad = {{ top: 20, right: 24, bottom: 46, left: 52 }};
  const cw = W - pad.left - pad.right;
  const ch = H - pad.top  - pad.bottom;

  // Each match is its own point — double GW matches are never merged
  const played = (player.gw_history || [])
    .filter(h => h.minutes > 0 && h.xfpl_hist != null)
    .map((h, i) => ({{ idx: i, gw: h.gw, xfpl: h.xfpl_hist, pts: h.total_points, minutes: h.minutes }}));

  if (!played.length) {{
    ctx.fillStyle = '#7890a8'; ctx.font = '13px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText('No history data available', W/2, H/2);
    return;
  }}

  // X positions evenly spaced by match index; GW numbers used only for labels
  const xScale = idx => pad.left + (played.length <= 1 ? cw / 2 : (idx / (played.length - 1)) * cw);
  const rawMax = Math.max(...played.map(d => d.xfpl));
  const yMax   = Math.ceil(rawMax * 1.15) || 6;
  const yScale = v => pad.top + ch * (1 - v / yMax);

  ctx.clearRect(0, 0, W, H);

  // Horizontal gridlines + y-axis labels
  const yTicks = 5;
  for (let i = 0; i <= yTicks; i++) {{
    const v = (yMax / yTicks) * i;
    const y = yScale(v);
    ctx.beginPath(); ctx.strokeStyle = '#2a3d56'; ctx.lineWidth = 1;
    ctx.moveTo(pad.left, y); ctx.lineTo(pad.left + cw, y); ctx.stroke();
    ctx.fillStyle = '#7890a8'; ctx.font = '11px -apple-system,sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText(v.toFixed(1), pad.left - 7, y + 4);
  }}

  // X-axis labels: GW number at each match position; suppress duplicate GW labels
  const labelStep = played.length <= 15 ? 1 : played.length <= 25 ? 2 : 3;
  played.forEach((d, i) => {{
    if (i % labelStep !== 0) return;
    // Don't repeat the same GW label twice in a row (double GW second leg)
    if (i > 0 && played[i].gw === played[i - 1].gw && (i - 1) % labelStep === 0) return;
    const x = xScale(d.idx);
    ctx.fillStyle = '#7890a8'; ctx.font = '11px -apple-system,sans-serif'; ctx.textAlign = 'center';
    ctx.fillText(d.gw, x, pad.top + ch + 18);
    ctx.beginPath(); ctx.strokeStyle = '#2a3d56'; ctx.lineWidth = 1;
    ctx.moveTo(x, pad.top + ch); ctx.lineTo(x, pad.top + ch + 4); ctx.stroke();
  }});

  // Axis labels
  ctx.fillStyle = '#7890a8'; ctx.font = '11px -apple-system,sans-serif'; ctx.textAlign = 'center';
  ctx.fillText('Gameweek', pad.left + cw / 2, H - 6);
  ctx.save(); ctx.translate(13, pad.top + ch / 2); ctx.rotate(-Math.PI / 2);
  ctx.fillText('xFPL', 0, 0); ctx.restore();

  // Line: break segments across blank GWs (GW number jumps by more than 1)
  ctx.strokeStyle = '#00c9a7'; ctx.lineWidth = 2; ctx.lineJoin = 'round';
  let segStart = true;
  played.forEach((d, i) => {{
    const x = xScale(d.idx), y = yScale(d.xfpl);
    if (segStart) {{
      ctx.beginPath(); ctx.moveTo(x, y); segStart = false;
    }} else if (d.gw > played[i-1].gw + 1) {{
      ctx.stroke(); ctx.beginPath(); ctx.moveTo(x, y);
    }} else {{
      ctx.lineTo(x, y);
    }}
  }});
  ctx.stroke();

  // Data points (circles)
  played.forEach(d => {{
    const x = xScale(d.idx), y = yScale(d.xfpl);
    ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI*2);
    ctx.fillStyle = '#00c9a7'; ctx.fill();
    ctx.strokeStyle = '#19253a'; ctx.lineWidth = 1.5; ctx.stroke();
  }});

  // Store for hover
  chartState.points = played.map(d => ({{
    gw: d.gw, xfpl: d.xfpl, pts: d.pts, minutes: d.minutes,
    cx: xScale(d.idx), cy: yScale(d.xfpl),
  }}));
}}

function chartHover(e) {{
  if (!chartState.points.length) return;
  const rect = this.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  let nearest = null, best = Infinity;
  chartState.points.forEach(p => {{
    const d = Math.hypot(mx - p.cx, my - p.cy);
    if (d < best) {{ best = d; nearest = p; }}
  }});
  const tt = document.getElementById('chart-tooltip');
  if (nearest && best < 36) {{
    tt.innerHTML = `<strong>GW${{nearest.gw}}</strong><br>xFPL: ${{nearest.xfpl.toFixed(2)}}<br>Actual pts: ${{nearest.pts}}<br>${{nearest.minutes}} mins`;
    // Keep tooltip inside canvas bounds
    const cw = this.clientWidth;
    const left = nearest.cx + 14 > cw - 130 ? nearest.cx - 130 : nearest.cx + 14;
    tt.style.left = left + 'px';
    tt.style.top  = (nearest.cy - 14) + 'px';
    tt.style.display = 'block';
  }} else {{
    tt.style.display = 'none';
  }}
}}

window.addEventListener('resize', () => {{
  if (chartState.player && document.getElementById('tab-chart').style.display !== 'none')
    drawChart();
}});

// Init
refresh();
</script>
</body>
</html>"""


def main():
    print("=== generate_dashboard.py ===")

    players = load("data/merged_players.json")
    teams_path = Path("data/merged_teams.json")
    if teams_path.exists():
        teams = load(str(teams_path))
    else:
        teams = []
        print("  Warning: merged_teams.json not found — Teams tab will be empty. Run the full pipeline to generate it.")
    generated_at = datetime.now().strftime("%d %b %Y, %H:%M")

    html = build_html(players, teams, load_my_team(), generated_at)

    out_path = Path("fpl_dashboard.html")
    out_path.write_text(html, encoding="utf-8")
    print(f"  Dashboard written -> {out_path.resolve()}")
    print(f"  {len(players)} players · generated {generated_at}")

    # Open in default browser
    url = out_path.resolve().as_uri()
    print(f"  Opening in browser: {url}")
    webbrowser.open(url)

    print("=== generate_dashboard.py complete ===\n")
    print(f"FPL dashboard ready: {out_path.resolve()}")


if __name__ == "__main__":
    main()
