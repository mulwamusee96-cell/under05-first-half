import json, math, os, re, requests
from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))
now = datetime.now(EAT)

LEAGUES = [
    ("Egypt Premier League", "egy.1"),
    ("Saudi Pro League", "ksa.1"),
    ("Morocco Botola", "mar.1"),
    ("Tunisia Ligue 1", "tun.1"),
    ("Algeria Ligue 1", "alg.1"),
    ("Greek Super League", "gre.1"),
    ("Primeira Liga", "por.1"),
]

try:
    r = requests.get(
        "https://sports.core.api.espn.com/v2/sports/soccer/leagues",
        params={"limit": 1000}, timeout=20)
    for item in r.json().get("items", []):
        ref = item.get("$ref", "")
        slug = ref.rstrip("/").split("/")[-1].split("?")[0]
        if slug[:3] in ("egy", "mar", "tun", "alg", "rsa", "qat", "uae", "irn", "irq", "jor", "lby", "nga", "gha"):
            print("LIGI ILIYOPATIKANA:", slug)
except Exception as e:
    print("Discovery imeshindwa", e)

months = sorted({(now + timedelta(days=d)).strftime("%Y%m") for d in (-90, -60, -30, 0)})
history, fixtures, league_ht, seen = {}, [], {}, set()

def minute_of(detail):
    m = re.match(r"(\d+)", detail.get("clock", {}).get("displayValue", "") or "")
    return int(m.group(1)) if m else None

for league, code in LEAGUES:
    found = 0
    for month in months:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard"
        try:
            r = requests.get(url, params={"dates": month, "limit": 500}, timeout=20)
            events = r.json().get("events", [])
        except Exception as e:
            print(league, month, "imeshindwa", e)
            continue
        found += len(events)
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
                        tid, oid = team["team"]["id"], opp["team"]["id"]
                        history.setdefault(tid, []).append({
                            "date": date, "side": side,
                            "scored": ht[tid], "conceded": ht[oid],
                            "early": early[tid] + early[oid],
                            "total": total_ht,
                        })
                elif date.date() == now.date() and date > now:
                    fixtures.append({
                        "home": home["team"]["displayName"], "away": away["team"]["displayName"],
                        "home_id": home["team"]["id"], "away_id": away["team"]["id"],
                        "league": league, "date": date,
                    })
            except Exception:
                continue
    print(league, code, "mechi zilizopatikana:", found)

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
        "early_games": sum(1 for g in chosen if g["early"] > 0),
        "recent_zeros": sum(1 for g in recent if g["total"] == 0),
        "recent_total": sum(g["total"] for g in recent) / len(recent),
    }

qualified = []
for f in fixtures:
    h = profile(f["home_id"], "home")
    a = profile(f["away_id"], "away")
    if not h or not a:
        continue
    league_games = league_ht.get(f["league"], [])
    league_avg = sum(league_games) / len(league_games) if len(league_games) >= 20 else 0.95
    home_xg = (h["scored"] + a["conceded"]) / 2
    away_xg = (a["scored"] + h["conceded"]) / 2
    expected = 0.65 * (home_xg + away_xg) + 0.35 * league_avg
    expected *= 1 + 0.08 * ((h["recent_total"] + a["recent_total"]) / 2 - league_avg)
    probability = math.exp(-max(expected, 0.05))
    f.update({"h": h, "a": a, "league_avg": league_avg,
              "expected": expected, "probability": probability})
    print(f["league"], f["home"], "vs", f["away"], round(probability * 100), "%")
    if (probability >= 0.53 and h["zeros"] >= 5 and a["zeros"] >= 5
            and h["early_games"] <= 4 and a["early_games"] <= 4
            and h["recent_zeros"] >= 2 and a["recent_zeros"] >= 2):
        qualified.append(f)

qualified.sort(key=lambda x: x["probability"], reverse=True)
picks = qualified[:3]

print("Mechi za leo:", len(fixtures), "zilizopita uchambuzi:", len(qualified))

with open("picks.json", "w") as fh:
    json.dump({"date": now.strftime("%d/%m/%Y"), "picks": [
        {"home": p["home"], "away": p["away"], "league": p["league"],
         "time": p["date"].strftime("%H:%M"),
         "probability": round(p["probability"] * 100)} for p in picks
    ]}, fh, ensure_ascii=False, indent=2)

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if token:
    if picks:
        lines = [f"🔥 UNDER 0.5 FIRST HALF - {now.strftime('%d/%m/%Y')}", ""]
        for i, p in enumerate(picks, 1):
            h, a = p["h"], p["a"]
            lines.append(f"{i}. {p['home']} vs {p['away']}")
            lines.append(f"   {p['league']} | {p['date'].strftime('%H:%M')} | Uwezekano wa 0-0 HT: {round(p['probability'] * 100)}%")
            lines.append(f"   HT 0-0 mechi 10: {h['zeros']}/10 + {a['zeros']}/10 | za mwisho 5: {h['recent_zeros']}/5 + {a['recent_zeros']}/5")
            lines.append(f"   Goals HT kwa mechi: {h['scored']:.2f} dhidi ya {a['conceded']:.2f} | {a['scored']:.2f} dhidi ya {h['conceded']:.2f}")
            lines.append(f"   Goal dakika 0-30: {h['early_games']}/10 + {a['early_games']}/10")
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
