import json, math, os, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)

LEAGUES = [
    ("Premier League", "eng.1"), ("Championship", "eng.2"),
    ("League One", "eng.3"), ("League Two", "eng.4"),
    ("La Liga", "esp.1"), ("La Liga 2", "esp.2"),
    ("Serie A", "ita.1"), ("Serie B", "ita.2"),
    ("Bundesliga", "ger.1"), ("Bundesliga 2", "ger.2"),
    ("Ligue 1", "fra.1"), ("Ligue 2", "fra.2"),
    ("Eredivisie", "ned.1"), ("Primeira Liga", "por.1"),
    ("Belgian Pro League", "bel.1"), ("Scottish Premiership", "sco.1"),
    ("Turkish Super Lig", "tur.1"), ("Greek Super League", "gre.1"),
    ("Saudi Pro League", "ksa.1"), ("South Africa Premiership", "rsa.1"),
    ("Austrian Bundesliga", "aut.1"), ("Swiss Super League", "sui.1"),
    ("Danish Superliga", "den.1"), ("Czech First League", "cze.1"),
    ("Polish Ekstraklasa", "pol.1"), ("Croatian HNL", "cro.1"),
    ("Norwegian Eliteserien", "nor.1"), ("Swedish Allsvenskan", "swe.1"),
    ("Liga MX", "mex.1"), ("MLS", "usa.1"),
    ("Brazil Serie A", "bra.1"), ("Argentina Liga Profesional", "arg.1"),
    ("Chile Primera", "chi.1"), ("Colombia Primera A", "col.1"),
    ("Japan J1 League", "jpn.1"), ("South Korea K League 1", "kor.1"),
    ("Australia A-League", "aus.1"),
]

months = sorted({(now + timedelta(days=d)).strftime("%Y%m") for d in (-90, -60, -30, 0, 10)})
history, fixtures, league_goals, seen = {}, [], {}, set()
session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

for league, code in LEAGUES:
    found = 0
    for month in months:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard"
        try:
            r = session.get(url, params={"dates": month, "limit": 500}, timeout=20)
            if r.status_code != 200:
                continue
            events = r.json().get("events", [])
        except Exception:
            continue
        found += len(events)
        for ev in events:
            if ev.get("id") in seen:
                continue
            seen.add(ev.get("id"))
            try:
                comp = ev["competitions"][0]
                teams = {c["homeAway"]: c for c in comp["competitors"]}
                home, away = teams["home"], teams["away"]
                date = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(EAT)
                if ev["status"]["type"]["completed"]:
                    if date < now - timedelta(days=90):
                        continue
                    hs, as_ = int(home["score"]), int(away["score"])
                    total = hs + as_
                    league_goals.setdefault(league, []).append(total)
                    history.setdefault(home["team"]["id"], []).append({
                        "date": date, "side": "home", "scored": hs,
                        "conceded": as_, "total": total, "opp": away["team"]["id"]})
                    history.setdefault(away["team"]["id"], []).append({
                        "date": date, "side": "away", "scored": as_,
                        "conceded": hs, "total": total, "opp": home["team"]["id"]})
                elif now < date <= now + timedelta(days=3):
                    fixtures.append({
                        "home": home["team"]["displayName"], "away": away["team"]["displayName"],
                        "home_id": home["team"]["id"], "away_id": away["team"]["id"],
                        "league": league, "date": date,
                    })
            except Exception:
                continue
    print(league, code, "mechi:", found)

def chosen_games(team_id, side):
    games = sorted(history.get(team_id, []), key=lambda x: x["date"], reverse=True)
    sided = [g for g in games if g["side"] == side]
    return sided[:10] if len(sided) >= 6 else games[:10]

def profile(team_id, side):
    chosen = chosen_games(team_id, side)
    if len(chosen) < 6:
        return None
    recent = chosen[:5]
    return {
        "games": len(chosen),
        "overs": sum(1 for g in chosen if g["total"] >= 2),
        "under25": sum(1 for g in chosen if g["total"] <= 2),
        "recent_under25": sum(1 for g in recent if g["total"] <= 2),
        "scored": sum(g["scored"] for g in chosen) / len(chosen),
        "conceded": sum(g["conceded"] for g in chosen) / len(chosen),
        "recent_overs": sum(1 for g in recent if g["total"] >= 2),
        "recent_total": sum(g["total"] for g in recent) / len(recent),
        "btts": sum(1 for g in chosen if g["scored"] > 0 and g["conceded"] > 0),
    }

def expected_goals(f, h, a, league_avg):
    home_xg = (h["scored"] + a["conceded"]) / 2
    away_xg = (a["scored"] + h["conceded"]) / 2
    expected = 0.65 * (home_xg + away_xg) + 0.35 * league_avg
    expected *= 1 + 0.05 * ((h["recent_total"] + a["recent_total"]) / 2 - league_avg)
    return max(expected, 0.1)

def head_to_head(home_id, away_id):
    games = [g for g in history.get(home_id, []) if g["opp"] == away_id]
    games = sorted(games, key=lambda x: x["date"], reverse=True)[:5]
    if not games:
        return None
    return sum(1 for g in games if g["total"] >= 2), len(games)

league_avg_map = {k: sum(v) / len(v) for k, v in league_goals.items() if len(v) >= 20}

# OVER 1.5
analyzed = []
for f in fixtures:
    h = profile(f["home_id"], "home")
    a = profile(f["away_id"], "away")
    if not h or not a:
        continue
    league_avg = league_avg_map.get(f["league"], 2.6)
    expected = expected_goals(f, h, a, league_avg)
    probability = 1 - math.exp(-expected) * (1 + expected)
    h2h = head_to_head(f["home_id"], f["away_id"])
    if h2h and h2h[1] >= 3:
        probability += 0.03 * (h2h[0] / h2h[1] - 0.7)
    probability = min(max(probability, 0.01), 0.97)
    if probability >= 0.78 and h["overs"] >= 7 and a["overs"] >= 7 and h["recent_overs"] >= 3 and a["recent_overs"] >= 3:
        tier = "A"
    elif probability >= 0.74 and h["overs"] >= 6 and a["overs"] >= 6 and h["recent_overs"] >= 3 and a["recent_overs"] >= 3:
        tier = "B"
    elif probability >= 0.70 and h["overs"] >= 6 and a["overs"] >= 6:
        tier = "C"
    else:
        tier = "D"
    analyzed.append({**f, "h": h, "a": a, "expected": expected,
                     "probability": probability, "tier": tier, "h2h": h2h})

analyzed.sort(key=lambda x: (x["tier"], -x["probability"]))
picks, used_teams = [], set()
for f in analyzed:
    if f["home_id"] in used_teams or f["away_id"] in used_teams:
        continue
    picks.append(f)
    used_teams.update([f["home_id"], f["away_id"]])
    if len(picks) == 7:
        break
print("Over 1.5 picks:", len(picks))

# UNDER 2.5 kutoka ligi 2 zenye goals chache zaidi
league_avgs = sorted((avg, name) for name, avg in league_avg_map.items()
                      if len(league_goals[name]) >= 30)
under_leagues = [name for avg, name in league_avgs[:2]]
print("Ligi za Under 2.5:", [(name, round(avg, 2)) for avg, name in league_avgs[:2]])

under_analyzed = []
for f in fixtures:
    if f["league"] not in under_leagues:
        continue
    if f["home_id"] in used_teams or f["away_id"] in used_teams:
        continue
    h = profile(f["home_id"], "home")
    a = profile(f["away_id"], "away")
    if not h or not a:
        continue
    expected = expected_goals(f, h, a, league_avg_map[f["league"]])
    probability = math.exp(-expected) * (1 + expected + expected ** 2 / 2)
    if probability >= 0.72 and h["under25"] >= 7 and a["under25"] >= 7 and h["recent_under25"] >= 3 and a["recent_under25"] >= 3:
        tier = "A"
    elif probability >= 0.65 and h["under25"] >= 6 and a["under25"] >= 6:
        tier = "B"
    else:
        tier = "C"
    under_analyzed.append({**f, "h": h, "a": a, "expected": expected,
                           "probability": probability, "tier": tier})

under_analyzed.sort(key=lambda x: (x["tier"], -x["probability"]))
under_picks, under_used = [], set()
for f in under_analyzed:
    if f["home_id"] in under_used or f["away_id"] in under_used:
        continue
    under_picks.append(f)
    under_used.update([f["home_id"], f["away_id"]])
    if len(under_picks) == 3:
        break
print("Under 2.5 picks:", len(under_picks))
for p in under_picks:
    print(p["tier"], p["home"], "vs", p["away"], round(p["probability"] * 100), "%")

with open("picks.json", "w") as fh:
    json.dump({"date": now.strftime("%d/%m/%Y"),
               "over15": [{"home": p["home"], "away": p["away"], "league": p["league"],
                           "time": p["date"].strftime("%d/%m %H:%M"), "tier": p["tier"],
                           "probability": round(p["probability"] * 100)} for p in picks],
               "under25": [{"home": p["home"], "away": p["away"], "league": p["league"],
                            "time": p["date"].strftime("%d/%m %H:%M"), "tier": p["tier"],
                            "probability": round(p["probability"] * 100)} for p in under_picks]},
              fh, ensure_ascii=False, indent=2)

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if token:
    lines = [f"🔥 OVER 1.5 FULL TIME - TOP 7 - {now.strftime('%d/%m/%Y')}", ""]
    for i, p in enumerate(picks, 1):
        h, a = p["h"], p["a"]
        lines.append(f"{i}. [{p['tier']}] {p['home']} vs {p['away']}")
        lines.append(f"   {p['league']} | {p['date'].strftime('%d/%m %H:%M')} | Over 1.5: {round(p['probability'] * 100)}%")
        lines.append(f"   Over 1.5: {h['overs']}/{h['games']} + {a['overs']}/{a['games']} | Mwisho 5: {h['recent_overs']}/5 + {a['recent_overs']}/5")
        lines.append(f"   Goals zinazotarajiwa: {p['expected']:.2f} | BTTS: {h['btts']}/{h['games']} + {a['btts']}/{a['games']}")
        if p["h2h"]:
            lines.append(f"   Head to head Over 1.5: {p['h2h'][0]}/{p['h2h'][1]}")
    lines.append("")
    lines.append("✅ Tip: Over 1.5 Full Time")
    if under_picks:
        lines.append("")
        lines.append("🛡️ UNDER 2.5 FULL TIME - TOP 3")
        lines.append(f"Ligi zenye goals chache: {', '.join(under_leagues)}")
        lines.append("")
        for i, p in enumerate(under_picks, 1):
            h, a = p["h"], p["a"]
            lines.append(f"{i}. [{p['tier']}] {p['home']} vs {p['away']}")
            lines.append(f"   {p['league']} | {p['date'].strftime('%d/%m %H:%M')} | Under 2.5: {round(p['probability'] * 100)}%")
            lines.append(f"   Under 2.5: {h['under25']}/{h['games']} + {a['under25']}/{a['games']} | Mwisho 5: {h['recent_under25']}/5 + {a['recent_under25']}/5")
            lines.append(f"   Goals zinazotarajiwa: {p['expected']:.2f}")
        lines.append("")
        lines.append("✅ Tip: Under 2.5 Full Time")
    lines.append("@mpira_colab_254")
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": "@mpira_colab_254", "text": "\n".join(lines)},
        timeout=20,
    )
    print("Telegram:", r.status_code, r.text[:300])
