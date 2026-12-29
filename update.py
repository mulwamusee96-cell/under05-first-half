import json, math, os, re, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)

LEAGUES = [
    ("Serie B", "ita.2"), ("La Liga 2", "esp.2"), ("Ligue 2", "fra.2"),
    ("Primeira Liga", "por.1"), ("Greek Super League", "gre.1"),
    ("Championship", "eng.2"), ("League One", "eng.3"), ("League Two", "eng.4"),
    ("Serie A", "ita.1"), ("La Liga", "esp.1"), ("Ligue 1", "fra.1"),
    ("Scottish Premiership", "sco.1"), ("Turkish Super Lig", "tur.1"),
    ("Belgian Pro League", "bel.1"), ("Bundesliga 2", "ger.2"),
    ("Eredivisie", "ned.1"), ("Austrian Bundesliga", "aut.1"),
    ("Swiss Super League", "sui.1"), ("Danish Superliga", "den.1"),
    ("Czech First League", "cze.1"),
]

months = sorted({(now + timedelta(days=d)).strftime("%Y%m") for d in (-90, -60, -30, 0)})
history, fixtures, league_ht, seen = {}, [], {}, set()

def minute_of(detail):
    m = re.match(r"(\d+)", detail.get("clock", {}).get("displayValue", "") or "")
    return int(m.group(1)) if m else None

for league, code in LEAGUES:
    for month in months:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard"
        try:
            r = requests.get(url, params={"dates": month, "limit": 500}, timeout=20)
            events = r.json().get("events", [])
        except Exception as e:
            print(league, month, "imeshindwa", e)
            continue
        for ev in events:
            if ev["id"] in seen:
                continue
            seen.add(ev["id"])
            try:
                comp = ev["competitions"][0]
                teams = {c["homeAway"]: c for c in comp["competitors"]}
                home, away = teams["home"], teams["away"]
                date = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(EAT)
                if ev["status"]["type"]["completed"]:
                    if date < now - timedelta(days=90):
                        continue
                    final = int(home["score"]) + int(away["score"])
                    goals = [d for d in comp.get("details", []) if d.get("scoringPlay")]
                    if final > 0 and not goals:
                        continue
                    ht = {home["team"]["id"]: 0, away["team"]["id"]: 0}
                    early = {home["team"]["id"]: 0, away["team"]["id"]: 0}
                    ok = True
                    for g in goals:
                        minute = minute_of(g)
                        scorer = str(g.get("team", {}).get("id", ""))
                        if minute is None or scorer not in ht:
                            ok = False
                            break
                        if minute <= 45:
                            ht[scorer] += g.get("scoreValue", 1)
                        if minute <= 30:
                            early[scorer] += g.get("scoreValue", 1)
                    if not ok:
                        continue
                    total_ht = sum(ht.values())
                    league_ht.setdefault(league, []).append(total_ht)
                    for side, team, opp in (("home", home, away), ("away", away, home)):
                        tid
