import json, math, os, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)
SEASON = now.year if now.month >= 7 else now.year - 1

LEAGUES = {
    233: "Egypt Premier League",
    307: "Saudi Pro League",
    200: "Morocco Botola",
    202: "Tunisia Ligue 1",
    186: "Algeria Ligue 1",
    197: "Greek Super League",
    94: "Primeira Liga",
}

headers = {"x-apisports-key": os.environ["API_FOOTBALL_KEY"]}
BASE = "https://v3.football.api-sports.io"

def get(path, params):
    r = requests.get(BASE + path, headers=headers, params=params, timeout=20)
    data = r.json()
    if data.get("errors"):
        print("API error:", data["errors"])
    return data.get("response", [])

history, league_ht = {}, {}
for league_id, league in LEAGUES.items():
    games = get("/fixtures", {"league": league_id, "season": SEASON, "status": "FT"})
    used = 0
    for g in games:
        ht_home = g["score"]["halftime"]["home"]
        ht_away = g["score"]["halftime"]["away"]
        if ht_home is None or ht_away is None:
            continue
        date = datetime.fromisoformat(g["fixture"]["date"]).astimezone(EAT)
        if date < now - timedelta(days=120):
            continue
        used += 1
        total = ht_home + ht_away
        league_ht.setdefault(league, []).append(total)
        home, away = g["teams"]["home"], g["teams"]["away"]
        history.setdefault(home["id"], []).append({
            "date": date, "side": "home", "scored": ht_home,
            "conceded": ht_away, "total": total})
        history.setdefault(away["id"], []).append({
            "date": date, "side": "away", "scored": ht_away,
            "conceded": ht_home, "total": total})
    print(league, league_id, "mechi za nyuma zenye HT score:", used)

fixtures = []
for day in (now, now + timedelta(days=1)):
    for g in get("/fixtures", {"date": day.strftime("%Y-%m-%d"), "timezone": "Africa/Nairobi"}):
        league_id = g["league"]["id"]
        if league_id not in LEAGUES:
            continue
        date = datetime.fromisoformat(g["fixture"]["date"]).astimezone(EAT)
        if date <= now or g["fixture"]["status"]["short"] != "NS":
            continue
        fixtures.append({
            "home": g["teams"]["home"]["name"], "away": g["teams"]["away"]["name"],
            "home_id": g["teams"]["home"]["id"], "away_id": g["teams"]["away"]["id"],
            "league": LEAGUES[league_id], "date": date,
        })

def profile(team_id, side):
    games = sorted(history.get(team_id, []), key=lambda x: x["date"], reverse=True)
    sided = [g for g in games if g["side"] == side]
    chosen = sided[:10] if len(sided) >= 6 else games[:10]
    if len(chosen) < 8:
        return None
    recent = chosen[:5]
    return {
        "games": len(chosen),
        "zeros": sum(1 for g in chosen if g["total"] == 0),
        "scored": sum(g["scored"] for g in chosen) / len(chosen),
        "conceded": sum(g["conceded"] for g in chosen) / len(chosen),
        "recent_zeros": sum(1 for g in recent if g["total"] == 0),
        "recent_total": sum(g["total"] for g in recent) / len(recent),
    }

qualified = []
for f in fixtures:
    h = profile(f["home_id"], "home")
    a = profile(f["away_id"], "away")
    if not h or not a:
        print("Data haitoshi:", f["home"], "vs", f["away"])
        continue
    league_games = league_ht.get(f["league"], [])
    league_avg = sum(league_games) / len(league_games) if len(league_games) >= 20 else 0.95
    home_xg = (h["scored"] + a["conceded"]) / 2
    away_xg = (a["scored"] + h["conceded"]) / 2
    expected = 0.65 * (home_xg + away_xg) + 0.35 * league_avg
    expected *= 1 + 0.08 * ((h["recent_total"] + a["recent_total"]) / 2 - league_avg)
    probability = math.exp(-max(expected, 0.05))
    f.update({"h": h, "a": a, "probability": probability})
    print(f["league"], f["home"], "vs", f["away"],
          f["date"].strftime("%d/%m %H:%M"), round(probability * 100), "%")
    if (probability >= 0.53 and h["zeros"] >= 5 and a["zeros"] >= 5
            and h["recent_zeros"] >= 2 and a["recent_zeros"] >= 2):
        qualified.append(f)

qualified.sort(key=lambda x: x["probability"], reverse=True)
picks = qualified[:3]
print("Mechi leo+kesho:", len(fixtures), "zilizopita uchambuzi:", len(qualified))

with open("picks.json", "w") as fh:
    json.dump({"date": now.strftime("%d/%m/%Y"), "picks": [
        {"home": p["home"], "away": p["away"], "league": p["league"],
         "time": p["date"].strftime("%d/%m %H:%M"),
         "probability": round(p["probability"] * 100)} for p in picks
    ]}, fh, ensure_ascii=False, indent=2)

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if token:
    if picks:
        lines = [f"🔥 UNDER 0.5 FIRST HALF - {now.strftime('%d/%m/%Y')}", ""]
        for i, p in enumerate(picks, 1):
            h, a = p["h"], p["a"]
            lines.append(f"{i}. {p['home']} vs {p['away']}")
            lines.append(f"   {p['league']} | {p['date'].strftime('%d/%m %H:%M')} | Uwezekano wa 0-0 HT: {round(p['probability'] * 100)}%")
            lines.append(f"   HT 0-0 mechi 10: {h['zeros']}/10 + {a['zeros']}/10 | za mwisho 5: {h['recent_zeros']}/5 + {a['recent_zeros']}/5")
            lines.append(f"   Goals HT kwa mechi: {h['scored']:.2f} dhidi ya {a['conceded']:.2f} | {a['scored']:.2f} dhidi ya {h['conceded']:.2f}")
        lines.append("")
        lines.append("✅ Tip: Under 0.5 First Half")
    else:
        lines = [
            f"⚠️ UNDER 0.5 FIRST HALF - {now.strftime('%d/%m/%Y')}",
            "",
            "Hakuna pick yenye nguvu leo.",
            "Hakuna mechi iliyofika 53% baada ya uchambuzi, hatulazimishi bet.",
        ]
    lines.append("@mpira_colab_254")
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": "@mpira_colab_254", "text": "\n".join(lines)},
        timeout=20,
    )
    print("Telegram:", r.status_code, r.text[:300])
