"""
config.py
Settings for the "My Team" tab. Nothing here affects the other tabs.
"""

# Your FPL team ID (the number in the URL of your FPL "Points" page)
FPL_TEAM_ID = 4459616

# --- Match window ---
WINDOW_MATCHES = 6      # how many of each club's latest completed matches to judge
MATCH_DECAY    = 0.9    # latest match counts 1.0, the one before 0.9, then 0.81 ...
MIN_MATCHES    = 4      # fewer than this -> "Not enough data"

# --- Fixture adjustment inside match-level xFPL ---
ROLLING_MATCHES  = 10   # team form = average of up to this many matches before kick-off
MIN_PRIOR_GAMES  = 3    # fewer earlier matches than this -> no adjustment
ADJUST_MIN       = 0.7
ADJUST_MAX       = 1.4

# --- Peer group ---
PEER_COUNT        = 15    # closest-priced players to compare with
PEER_MIN_COUNT    = 8     # fewer than this in range -> use the price trend line
PEER_PRICE_RANGE  = 1.5   # £m either side
REGULAR_AVG_MINS  = 60    # peers and replacements must average this over the window

# --- Verdicts ---
# Match counts are "out of 6" and are scaled (rounding up) for other totals.
VERDICT_BASE_MATCHES = 6
MISSED_FOR_AVAILABILITY = 2
BELOW_FOR_REVIEW        = 5
BELOW_FOR_WATCH         = 4
BOTTOM_PERCENTILE       = 100 / 3   # "bottom third"

# --- Replacements ---
REPLACEMENT_COUNT = 3
MAX_PER_CLUB      = 3
