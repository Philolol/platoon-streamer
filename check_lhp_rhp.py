#!/usr/bin/env python3
"""
Daily MLB Matchup Alert
-----------------------
For a list of watched players, checks today's MLB schedule and posts a single
combined Discord message when any of their matchup conditions are met:
 
  * Ildemaro Vargas (ARI) — facing LHP
  * Miguel Vargas   (CWS) — facing LHP
  * Mickey Moniak   (COL) — facing RHP AND playing at home
 
Stays silent if zero conditions trigger (no games, unannounced starters,
wrong handedness, or away game for Moniak).
 
Env:
  DISCORD_WEBHOOK_URL  (required)
"""
 
import json
import os
import sys
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
 
CENTRAL = ZoneInfo("America/Chicago")
WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")
 
# Watch list. To add/remove a player, edit this list.
#   want_hand: "L" (alert when opposing starter is left-handed) or "R"
#   home_only: True  -> only alert when the player's team is hosting
WATCHES = [
    {
        "player":    "Ildemaro Vargas",
        "team_id":   109,   # Arizona Diamondbacks
        "team_abbr": "ARI",
        "want_hand": "L",
        "home_only": False,
    },
    {
        "player":    "Miguel Vargas",
        "team_id":   145,   # Chicago White Sox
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
        "team_id":   115,   # Colorado Rockies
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
        "player":    "Ozzie Albies",
        "team_id":   144,  
        "team_abbr": "ATL",
        "want_hand": "L",
        "home_only": False,
    }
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
            # Discord's edge (Cloudflare) blocks the default Python-urllib UA
            # with HTTP 403. Any browser-style/custom UA gets through.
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
 
 
# Cache pitcher handedness across watches (in case two watches share an opponent)
_hand_cache = {}
def pitcher_hand(pid):
    if pid in _hand_cache:
        return _hand_cache[pid]
    person = http_get_json(f"https://statsapi.mlb.com/api/v1/people/{pid}")
    code = person["people"][0].get("pitchHand", {}).get("code", "?")
    _hand_cache[pid] = code
    return code
 
 
def fmt_time(game):
    try:
        dt_utc = datetime.fromisoformat(game["gameDate"].replace("Z", "+00:00"))
        return dt_utc.astimezone(CENTRAL).strftime("%-I:%M %p CT")
    except Exception:
        return "TBD"
 
 
def evaluate(watch, today):
    """Return a single short status line for this watch.
 
    Format: "✅ — Player (TEAM) — vs LHP <Pitcher>"
            "❌ — Player (TEAM) — vs RHP <Pitcher>"
            "❌ — Player (TEAM) — no game today"
    Doubleheaders combine pitchers with a slash.
    """
    label = f"{watch['player']} ({watch['team_abbr']})"
    games = fetch_team_games(watch["team_id"], today)
 
    if not games:
        print(f"  {label}: no game today.")
        return f"❌ — {label} — no game today"
 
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
 
    today = datetime.now(CENTRAL).strftime("%Y-%m-%d")
    print(f"Checking matchups for {today} (Central)")
 
    lines = [evaluate(w, today) for w in WATCHES]
    msg = "\n".join(lines)
    status = post_discord(msg)
    hits = sum(1 for l in lines if l.startswith("✅"))
    print(f"Posted to Discord (HTTP {status}). "
          f"{hits} ✅ / {len(lines) - hits} ❌.")
 
 
if __name__ == "__main__":
    main()
