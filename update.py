import json, os, re, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)

LEAGUES = [
    ("Serie B", "ita.2", 1), ("La Liga 2", "esp.2", 1),
    ("Ligue 2", "fra.2", 1), ("Primeira Liga", "por.1", 1),
    ("Greek Super League", "gre.1", 1), ("Championship", "eng.2", 1),
    ("League One", "eng.3", 1), ("Serie A", "ita.1", 2),
    ("La Liga", "esp.1", 2), ("Ligue 1", "fra.1", 2),
    ("Scottish Premiership", "sco.1", 2), ("Turkish Super Lig", "tur.1", 2),
    ("Belgian Pro League", "bel.1", 2),
]

months = sorted({(now + timedelta(days=d)).strftime("%Y%m") for d in (-60, -30, 0, 10)})
stats, fixtures, seen = {}, [], set()

def minute_of(detail):
    text = detail.get("clock", {}).get("displayValue", "")
    m = re.match(r"(\d+)", text or "")
    return int(m.group(1)) if m else None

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
                    if date < now - timedelta(days=60):
                        continue
                    final = int(home["score"]) + int(away["score"])
                    goals = [d for d in comp.get("details", []) if d.get("scoringPlay")]
                    if final > 0 and not goals:
                        continue
                    ht = 0
                    ok = True
                    for g in goals:
                        minute = minute_of(g)
                        if minute is None:
                            ok = False
                            break
                        if minute <= 45:
                            ht += g.get("scoreValue", 1)
                    if not ok:
                        continue
                    for t in (home, away):
                        stats.setdefault(t["team"]["id"], []).append((date, ht))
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
    if len(games) < 4:
        return None
    zeros = sum(1 for _, total in games if total == 0)
    return zeros, len(games), sum(t for _, t in games) / len(games)

qualified = []
for f in fixtures:
    h, a = team_ht(f["home_id"]), team_ht(f["away_id"])
    if not h or not a:
        continue
    f["home_ht"], f["home_games"] = h[0], h[1]
    f["away_ht"], f["away_games"] = a[0], a[1]
    f["total"] = h[0] + a[0]
    f["score"] = (h[0] / h[1] + a[0] / a[1]) * 10 - (h[2] + a[2]) * 3
    qualified.append(f)

tier1 = [f for f in qualified if f["tier"] == 1]
pool = tier1 if len(tier1) >= 8 else qualified
pool.sort(key=lambda x: x["score"], reverse=True)

picks = [{
    "home": f["home"], "away": f["away"], "league": f["league"],
    "time": f["date"].strftime("%d/%m %H:%M"),
    "home_ht": f["home_ht"], "home_games": f["home_games"],
    "away_ht": f["away_ht"], "away_games": f["away_games"],
    "total": f["total"],
} for f in pool[:4]]

print("Mechi zinazokuja:", len(fixtures), "zenye stats:", len(qualified))
print(picks)

if len(picks) == 4:
    with open("picks.json", "w") as fh:
        json.dump({"date": now.strftime("%d/%m/%Y"), "picks": picks}, fh, ensure_ascii=False, indent=2)

    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if token:
        lines = [f"🔥 UNDER 0.5 FIRST HALF - {now.strftime('%d/%m/%Y')}", ""]
        for i, p in enumerate(picks, 1):
            lines.append(f"{i}. {p['home']} vs {p['away']}")
            lines.append(f"   {p['league']} | {p['time']} | HT 0-0: {p['home_ht']}/{p['home_games']} + {p['away_ht']}/{p['away_games']}")
        lines.append("")
        lines.append("✅ Tip: Under 0.5 First Half")
        lines.append("@mpira_colab_254")
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": "@mpira_colab_254", "text": "\n".join(lines)},
            timeout=20,
        )
        print("Telegram:", r.status_code, r.text[:300])
else:
    print("Hakuna teams 4 zenye stats za kutosha, hakuna kilichotumwa")
