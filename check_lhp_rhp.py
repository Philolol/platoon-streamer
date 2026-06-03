#!/usr/bin/env python3

"""
Daily MLB Matchup Alert
-----------------------
Checks today's AND tomorrow's MLB schedule for watched players.
Posts a single combined Discord message organized by day.

Env:
  DISCORD_WEBHOOK_URL  (required)
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CENTRAL = ZoneInfo("America/Chicago")
WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")

WATCHES = [
    {
        "player":    "Ildemaro Vargas",
        "team_id":   109,
        "team_abbr": "ARI",
        "want_hand": "L",
        "home_only": False,
    },
    {
        "player":    "Miguel Vargas",
        "team_id":   145,
        "team_abbr": "CWS",
        "want_hand": "L",
        "home_only": True,
    },
    {
        "player":    "Sam Antonacci",
        "team_id":   145,
        "team_abbr": "CWS",
        "want_hand": "R",
        "home_only": False,
    },
    {
        "player":    "Mickey Moniak",
        "team_id":   115,
        "team_abbr": "COL",
        "want_hand": "R",
        "home_only": True,
    },
    {
        "player":    "Nathaniel Lowe",
        "team_id":   113,
        "team_abbr": "CIN",
        "want_hand": "R",
        "home_only": True,
    },
    {
        "player":    "Luke Raley",
        "team_id":   136,
        "team_abbr": "SEA",
        "want_hand": "R",
        "home_only": False,
    },
    {
        "player":    "Andrew Vaughn",
        "team_id":   158,
        "team_abbr": "MIL",
        "want_hand": "L",
        "home_only": False,
    },
    {
        "player":    "Jake Bauers",
        "team_id":   158,
        "team_abbr": "MIL",
        "want_hand": "R",
        "home_only": False,
    },
    {
        "player":    "Brandon Marsh",
        "team_id":   143,
        "team_abbr": "PHI",
        "want_hand": "R",
        "home_only": False,
    },
    {
        "player":    "Paul Goldschmidt",
        "team_id":   147,
        "team_abbr": "NYY",
        "want_hand": "L",
        "home_only": False,
    },
]


def http_get_json(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "mlb-matchup-alert/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def post_discord(content):
    payload = json.dumps({"content": content}).encode("utf-8")
    req = urllib.request.Request(
        WEBHOOK,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "platoon-streamer/1.0 (+https://github.com/Philolol/platoon-streamer)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def fetch_team_games(team_id, date_str):
    url = (
        "https://statsapi.mlb.com/api/v1/schedule"
        f"?sportId=1&teamId={team_id}&date={date_str}"
        "&hydrate=probablePitcher,team"
    )
    sched = http_get_json(url)
    if sched.get("totalGames", 0) == 0 or not sched.get("dates"):
        return []
    return sched["dates"][0]["games"]


_hand_cache = {}
def pitcher_hand(pid):
    if pid in _hand_cache:
        return _hand_cache[pid]
    person = http_get_json(f"https://statsapi.mlb.com/api/v1/people/{pid}")
    code = person["people"][0].get("pitchHand", {}).get("code", "?")
    _hand_cache[pid] = code
    return code


def evaluate(watch, date_str):
    """Return a status line for this watch on a given date."""
    label = f"{watch['player']} ({watch['team_abbr']})"
    games = fetch_team_games(watch["team_id"], date_str)

    if not games:
        print(f"  {label}: no game on {date_str}.")
        return f"❌ — {label} — no game"

    pitcher_strs = []
    any_qualifies = False

    for game in games:
        teams = game["teams"]
        is_home = teams["home"]["team"]["id"] == watch["team_id"]
        opp_side = "away" if is_home else "home"
        opponent = teams[opp_side]["team"]["name"]

        prob = teams[opp_side].get("probablePitcher")
        if not prob:
            pitcher_strs.append("TBD")
            print(f"  {label}: {'home' if is_home else 'away'} vs {opponent}, "
                  f"opposing starter TBD.")
            continue

        pname = prob.get("fullName", "Unknown")
        hand = pitcher_hand(prob["id"])
        hand_tag = "LHP" if hand == "L" else "RHP" if hand == "R" else f"{hand}HP"
        pitcher_strs.append(f"{hand_tag} {pname}")
        print(f"  {label}: {'home' if is_home else 'away'} vs {opponent}, "
              f"opp SP {pname} ({hand_tag})")

        hand_ok = (hand == watch["want_hand"])
        venue_ok = (not watch["home_only"]) or is_home
        if hand_ok and venue_ok:
            any_qualifies = True

    mark = "✅" if any_qualifies else "❌"
    return f"{mark} — {label} — vs {' / '.join(pitcher_strs)}"


def main():
    if not WEBHOOK:
        print("ERROR: DISCORD_WEBHOOK_URL not set", file=sys.stderr)
        sys.exit(1)

    now = datetime.now(CENTRAL)
    today     = now.strftime("%Y-%m-%d")
    tomorrow  = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    sections = []

    for date_str, label in [(today, "📅 TODAY"), (tomorrow, "📅 TOMORROW")]:
        print(f"\nChecking matchups for {date_str} ({label})")
        lines = [evaluate(w, date_str) for w in WATCHES]
        hits = sum(1 for l in lines if l.startswith("✅"))
        print(f"  {hits} ✅ / {len(lines) - hits} ❌")
        sections.append(f"**{label} — {date_str}**\n" + "\n".join(lines))

    msg = "\n\n".join(sections)
    status = post_discord(msg)
    print(f"\nPosted to Discord (HTTP {status}).")


if __name__ == "__main__":
    main()
