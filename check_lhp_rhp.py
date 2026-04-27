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
        "home_only": False,
    },
    {
        "player":    "Mickey Moniak",
        "team_id":   115,   # Colorado Rockies
        "team_abbr": "COL",
        "want_hand": "R",
        "home_only": True,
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
    """Return a list of alert lines for this watch (one per qualifying game)."""
    lines = []
    games = fetch_team_games(watch["team_id"], today)
 
    if not games:
        print(f"  {watch['player']} ({watch['team_abbr']}): no game today.")
        return lines
 
    for game in games:
        teams = game["teams"]
        if teams["home"]["team"]["id"] == watch["team_id"]:
            our_side, opp_side, is_home = "home", "away", True
        else:
            our_side, opp_side, is_home = "away", "home", False
 
        opponent = teams[opp_side]["team"]["name"]
 
        if watch["home_only"] and not is_home:
            print(f"  {watch['player']} ({watch['team_abbr']}): away @ {opponent}, "
                  f"home_only filter — skip.")
            continue
 
        prob = teams[opp_side].get("probablePitcher")
        if not prob:
            print(f"  {watch['player']} ({watch['team_abbr']}): "
                  f"vs {opponent}, opposing starter not announced.")
            continue
 
        pid = prob["id"]
        pname = prob.get("fullName", "Unknown")
        hand = pitcher_hand(pid)
        print(f"  {watch['player']} ({watch['team_abbr']}): "
              f"{'home' if is_home else 'away'} vs {opponent}, "
              f"opp SP {pname} ({hand}HP)")
 
        if hand != watch["want_hand"]:
            continue
 
        venue_tag = "home" if is_home else "away"
        hand_tag = "LHP" if hand == "L" else "RHP"
        venue_clause = " (home)" if watch["home_only"] and is_home else ""
        lines.append(
            f"- **{watch['player']}** ({watch['team_abbr']}) — "
            f"vs {hand_tag} {pname}{venue_clause} "
            f"({'vs' if is_home else '@'} {opponent}, {fmt_time(game)})"
        )
 
    return lines
 
 
def main():
    if not WEBHOOK:
        print("ERROR: DISCORD_WEBHOOK_URL not set", file=sys.stderr)
        sys.exit(1)
 
    today = datetime.now(CENTRAL).strftime("%Y-%m-%d")
    print(f"Checking matchups for {today} (Central)")
 
    all_hits = []
    for w in WATCHES:
        all_hits.extend(evaluate(w, today))
 
    if not all_hits:
        print("No matchup triggers today. Staying silent.")
        return
 
    header = f"**MLB matchups today ({today}):**"
    msg = header + "\n" + "\n".join(all_hits)
    status = post_discord(msg)
    print(f"Posted {len(all_hits)} matchup line(s) to Discord (HTTP {status}).")
 
 
if __name__ == "__main__":
    main()
 
