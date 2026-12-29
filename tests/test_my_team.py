"""
Tests for the My Team tab. Run with:  python -m unittest discover tests

EVERYTHING HERE IS INVENTED TEST DATA. Clubs are "T1", "T2"..., players are "TEST ...".
None of it is ever written to data/ or shown in the dashboard.
"""

import math
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

import config as cfg
import fetch_fpl
import generate_dashboard
import my_team

CLUBS = range(1, 21)


def test_league(gws=8, skip=(), extra=()):
    """20 clubs, one match per club per gameweek. `skip`/`extra` make blanks and doubles."""
    fixtures, fid = {}, 0
    for gw in range(1, gws + 1):
        for i in range(10):
            fid += 1
            if (gw, i) in skip:
                continue
            fixtures[fid] = {"gw": gw, "kickoff": f"2026-09-{gw:02d}T12:00:00Z", "home": i + 1, "away": 20 - i}
    for gw, home, away in extra:
        fid += 1
        fixtures[fid] = {"gw": gw, "kickoff": f"2026-09-{gw:02d}T20:00:00Z", "home": home, "away": away}

    def match(f, club, **kw):
        base = dict(fixture=f, home=fixtures[f]["home"] == club, price=5.0, minutes=90, points=4, xg=0.1,
                    xa=0.1, xgc=1.0, goals=0, assists=0, cs=0, gc=1, saves=0, bonus=0, dc=0)
        return {**base, **kw}

    players, pid = {}, 0
    for club in CLUBS:
        for pos, price in (("GKP", 4.5), ("DEF", 5.0), ("MID", 6.0), ("FWD", 7.0)):
            pid += 1
            players[pid] = {"name": f"TEST {pid}", "team": club, "position": pos, "price": round(price + club // 2 / 10, 1),
                            "status": "a", "news": "",
                            "matches": [match(f, club) for f, x in fixtures.items() if club in (x["home"], x["away"])]}
    return {"events": [{"id": g, "deadline": f"2026-09-{g:02d}T10:00:00Z", "finished": True}
                       for g in range(1, gws + 1)],
            "teams": {c: f"T{c}" for c in CLUBS}, "fixtures": fixtures, "players": players}


def merged_rows(raw):
    slot = {"gw": 9, "is_blank": False, "is_double": False, "fixtures": [{"opponent": 1}]}
    return [{"id": i, "web_name": p["name"], "team_id": p["team"], "team_short": f"T{p['team']}",
             "position": p["position"], "price": p["price"], "status": "a", "xfpl": 3 + i / 100,
             "fixtures": [slot] * 5} for i, p in raw["players"].items()]


def squad_info(ids, bank=1.0):
    return {"ok": True, "gw": 8, "current_gw": 8, "free_hit_skipped": False, "bank": bank, "player_ids": ids}


class MatchWindow(unittest.TestCase):
    def test_double_gameweek_counts_two_matches(self):
        hist = my_team.History(test_league(extra=[(8, 1, 2)]))
        gws = [m["gw"] for m in hist.snapshot(1, 6)["matches"]]
        self.assertEqual(gws, [4, 5, 6, 7, 8, 8])

    def test_blank_gameweek_is_skipped_not_scored_zero(self):
        hist = my_team.History(test_league(skip=[(7, 0)]))   # clubs 1 and 20 blank in GW7
        snap = hist.snapshot(1, 6)
        self.assertEqual([m["gw"] for m in snap["matches"]], [2, 3, 4, 5, 6, 8])
        self.assertEqual(snap["missed"], 0)

    def test_missed_match_scores_zero(self):
        raw = test_league()
        raw["players"][3]["matches"][-1].update(minutes=0, points=0, xg=0, xa=0, xgc=0, bonus=0)
        raw["players"][3]["matches"][0]["bonus"] = 3
        snap = my_team.History(raw).snapshot(3, 6)
        self.assertEqual(snap["missed"], 1)
        self.assertEqual((snap["matches"][-1]["xfpl"], snap["matches"][-1]["points"]), (0, 0))
        self.assertAlmostEqual(snap["avg_bonus"], 3 / 7)     # per appearance, not per match

    def test_weights(self):
        self.assertAlmostEqual(my_team.weighted_mean([0, 10]), 10 / 1.9)

    def test_too_few_matches(self):
        raw = test_league(gws=3)
        out = my_team.analyse(raw, squad_info([3]), merged_rows(raw))
        self.assertEqual(out["cards"][0]["verdict"], "Not enough data")

    def test_transfer_uses_club_at_the_time(self):
        raw = test_league()
        raw["players"][3]["team"] = 5      # moved after GW8; every match was for club 1
        hist = my_team.History(raw)
        self.assertTrue(all(m["club"] == 1 for m in hist.snapshot(3, 6)["matches"]))
        fid = hist.players[3]["matches"][-1]["fixture"]
        self.assertAlmostEqual(hist.team_xg[fid, 1], 0.4)


class MatchXfpl(unittest.TestCase):
    def test_defender_by_hand(self):
        raw = test_league()
        raw["players"][2]["matches"][-1].update(xg=0.2, xa=0.1, dc=10)
        m = my_team.History(raw).snapshot(2, 6)["matches"][-1]
        deduct = sum(math.exp(-1) / math.factorial(k) * (k // 2) for k in range(30))
        self.assertAlmostEqual(m["xfpl"], 2 + 0.2 * 6 + 0.1 * 3 + 4 * math.exp(-1) - deduct + 2)

    def test_goalkeeper_save_points_and_short_appearance(self):
        raw = test_league()
        raw["players"][1]["matches"][-1].update(saves=5)
        m = my_team.History(raw).snapshot(1, 6)["matches"][-1]
        self.assertEqual(m["saves_pts"], 1)
        raw = test_league()
        raw["players"][3]["matches"][-1].update(minutes=59, xg=0, xa=0)
        self.assertAlmostEqual(my_team.History(raw).snapshot(3, 6)["matches"][-1]["xfpl"], 1)

    def test_fixture_multiplier_uses_only_earlier_matches_and_is_capped(self):
        raw = test_league()
        for p in raw["players"].values():      # club 20 (club 1's opponent) concedes little until GW8
            if p["team"] == 20:
                for m in p["matches"]:
                    m["xgc"] = 0.1 if raw["fixtures"][m["fixture"]]["gw"] < 8 else 9.0
        hist = my_team.History(raw)
        last = hist.players[3]["matches"]
        self.assertEqual(hist.mult[last[-1]["fixture"], 1][0], cfg.ADJUST_MAX)
        self.assertEqual(hist.mult[last[0]["fixture"], 1], (1.0, 1.0))   # no history yet


class PeersAndVerdicts(unittest.TestCase):
    def test_peers(self):
        hist = my_team.History(test_league())
        regs = [hist.snapshot(i, 6) for i in hist.players]
        g = my_team.PeerGroup(regs[2], regs)
        self.assertFalse(g.trend)
        self.assertEqual(len(g.peers), 15)
        self.assertNotIn(3, [p["id"] for p in g.peers])

    def test_premium_player_uses_trend_line(self):
        raw = test_league()
        raw["players"][4]["price"] = 15.0
        for i, p in raw["players"].items():    # points rise exactly £1m = 1 point
            for m in p["matches"]:
                m["points"] = p["price"]
        card = my_team.analyse(raw, squad_info([4]), merged_rows(raw))["cards"][0]
        self.assertTrue(card["trend"] and card["low_confidence"])
        self.assertAlmostEqual(card["points"]["median"], 15.0, places=2)
        self.assertIn("Rough guess", card["reason"])

    def test_verdicts(self):
        low, mid, high = ({"pct": p, "median": 4.0} for p in (10, 50, 90))
        v = my_team.verdict
        self.assertEqual(v(6, 2, 6, low, low, 1, 1), "Availability")
        self.assertEqual(v(6, 0, 6, mid, low, 4, 1), "Running hot")
        self.assertEqual(v(6, 1, 5, low, low, 1, 1), "Review")
        self.assertEqual(v(6, 1, 4, low, low, 1, 1), "Watch")
        self.assertEqual(v(6, 0, 3, low, high, 1, 6), "Unlucky, hold")
        self.assertEqual(v(6, 0, 3, high, high, 6, 6), "Keep")
        third = {"pct": 100 * 5 / 15, "median": 4.0}           # exactly a third is not "bottom third"
        self.assertEqual(v(6, 0, 6, low, third, 1, 1), "Watch")

    def test_scaling_rounds_up(self):
        self.assertEqual([my_team.scaled(t, 4) for t in (2, 4, 5)], [2, 3, 4])
        self.assertEqual([my_team.scaled(t, 5) for t in (2, 4, 5)], [2, 4, 5])

    def test_replacements_respect_limits(self):
        raw = test_league()
        for m in raw["players"][3]["matches"][-2:]:
            m.update(minutes=0, points=0)
        rows = merged_rows(raw)
        by_id = {r["id"]: r for r in rows}
        by_id[79]["status"] = "i"
        def names(bank):
            out  = my_team.analyse(raw, squad_info([3, 73, 74, 76], bank), rows)
            card = next(c for c in out["cards"] if c["id"] == 3)
            self.assertEqual(card["verdict"], "Availability")
            self.assertTrue(all(r["gain"] > 0 for r in card["replacements"]))
            return [r["name"] for r in card["replacements"]]
        # Everyone is affordable, but 79 is injured and 75 would be a fourth player from club 19
        self.assertEqual(names(2.0), ["TEST 71", "TEST 67", "TEST 63"])
        # £6.0m + £0.8m: 71 costs £6.9m, so drops out
        self.assertEqual(names(0.8), ["TEST 67", "TEST 63", "TEST 59"])


class SquadApi(unittest.TestCase):
    BS = {"events": [{"id": 6, "is_current": False}, {"id": 7, "is_current": True}]}

    def call(self, replies):
        def get(url, **_):
            gw = int(url.split("/event/")[1].split("/")[0])
            r = mock.Mock()
            r.json.return_value = replies.get(gw)
            if gw not in replies:
                r.raise_for_status.side_effect = requests.HTTPError("503")
            return r
        with mock.patch.object(fetch_fpl.requests, "get", get), mock.patch.object(fetch_fpl.time, "sleep"), \
                mock.patch("sys.stderr"):
            return fetch_fpl.fetch_my_squad(self.BS, 1)

    @staticmethod
    def picks(chip, ids):
        return {"active_chip": chip, "entry_history": {"bank": 12}, "picks": [{"element": i} for i in ids]}

    def test_normal_week(self):
        s = self.call({7: self.picks("wildcard", [1, 2])})
        self.assertEqual((s["gw"], s["player_ids"], s["bank"]), (7, [1, 2], 1.2))

    def test_free_hit_uses_previous_week(self):
        s = self.call({7: self.picks("freehit", [9]), 6: self.picks(None, [1, 2])})
        self.assertEqual((s["gw"], s["free_hit_skipped"], s["player_ids"]), (6, True, [1, 2]))

    def test_failed_call_gives_message_not_crash(self):
        s = self.call({})
        self.assertFalse(s["ok"])
        out = my_team.analyse({}, s, [])
        html = generate_dashboard.build_html([], [], out, "TEST")
        self.assertIn("FPL did not return your squad", html)


if __name__ == "__main__":
    unittest.main()
