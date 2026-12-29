import json, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)

LEAGUES = [
    ("Serie B", "ita.2", 1), ("La Liga 2", "esp.2", 1),
    ("Ligue 2", "fra.2", 1), ("Primeira Liga", "por.1", 1),
    ("Egypt Premier League", "egy.1", 1), ("Kenya Premier League", "ken.1", 1),
    ("South Africa Premier League", "rsa.1", 1), ("Greek Super League", "gre.1", 1),
    ("Championship", "eng.2", 2), ("League One", "eng.3", 2),
    ("Serie A", "ita.1", 2), ("La Liga", "esp.1", 2),
    ("Ligue 1", "fra.1", 2), ("Scottish Premiership", "sco.1", 2),
    ("Turkish Super Lig", "tur.1", 2), ("Belgian Pro League", "bel.1", 2),
]

months = sorted({(now + timedelta(days=d)).strftime("%Y%m") for d in (-60, -30, 0, 10)})
print("Miezi:", months)
stats, fixtures, seen = {}, [], set()

for league, code, tier in LEAGUES:
    total_events = 0
    for month in months:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard"
        try:
            r = requests.get(url, params={"dates": month, "limit": 500}, timeout=20)
            events = r.json().get("events", [])
        except Exception as e:
            print(league, month, "imeshindwa", e)
            continue
        total_events += len(events)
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
                    if date >= now - timedelta(days=60):
                        total = home["linescores"][0]["value"] + away["linescores"][0]["value"]
                        for t in (home, away):
                            stats.setdefault(t["team"]["id"], []).append((date, total))
                elif now - timedelta(hours=2) <= date <= now + timedelta(days=3):
                    fixtures.append({
                        "home": home["team"]["displayName"], "away": away["team"]["displayName"],
                        "home_id": home["team"]["id"], "away_id": away["team"]["id"],
                        "league": league, "tier": tier, "date": date,
                    })
            except Exception:
                continue
    print(league, total_events)

def team_ht(team_id):
    games = sorted(stats.get(team_id, []), reverse=True)[:6]
    if not games:
        return 2, 0.8
    zeros = sum(1 for _, total in games if total == 0)
    return round(zeros * 6 / len(games)), sum(t for _, t in games) / len(games)

for f in fixtures:
    f["home_ht"], home_avg = team_ht(f["home_id"])
    f["away_ht"], away_avg = team_ht(f["away_id"])
    f["total"] = f["home_ht"] + f["away_ht"]
    f["score"] = f["total"] * 10 - (home_avg + away_avg) * 3

tier1 = [f for f in fixtures if f["tier"] == 1]
pool = tier1 if len(tier1) >= 8 else fixtures
pool.sort(key=lambda x: x["score"], reverse=True)

picks = [{
    "home": f["home"], "away": f["away"], "league": f["league"],
    "time": f["date"].strftime("%d/%m %H:%M"),
    "home_ht": f["home_ht"], "away_ht": f["away_ht"], "total": f["total"],
} for f in pool[:4]]

print("Mechi zinazokuja:", len(fixtures))
if len(picks) == 4:
    with open("picks.json", "w") as fh:
        json.dump({"date": now.strftime("%d/%m/%Y"), "picks": picks}, fh, ensure_ascii=False, indent=2)
    print("Imetuma teams 4:", picks)
else:
    print("Picks za zamani zimebaki")
    
import os
token = os.environ.get("TELEGRAM_BOT_TOKEN")
if token and len(picks) == 4:
    lines = [f"🔥 UNDER 0.5 FIRST HALF - {now.strftime('%d/%m/%Y')}", ""]
    for i, p in enumerate(picks, 1):
        lines.append(f"{i}. {p['home']} vs {p['away']}")
        lines.append(f"   {p['league']} | {p['time']} | HT 0-0: {p['home_ht']}/6 + {p['away_ht']}/6")
    lines.append("")
    lines.append("✅ Tip: Under 0.5 First Half")
    lines.append("@mpira_colab_254")
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": "@mpira_colab_254", "text": "\n".join(lines)},
        timeout=20,
    )
    print("Telegram:", r.status_code, r.text[:300])
