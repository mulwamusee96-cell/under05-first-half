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
    for month in months:
        try:
            r = session.get(
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard",
                params={"dates": month, "limit": 500}, timeout=20)
            if r.status_code != 200:
                continue
            events = r.json().get("events", [])
        except Exception:
            continue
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
                        "conceded": as_, "total": total})
                    history.setdefault(away["team"]["id"], []).append({
                        "date": date, "side": "away", "scored": as_,
                        "conceded": hs, "total": total})
                elif now < date <= now + timedelta(days=3):
                    fixtures.append({
                        "home": home["team"]["displayName"],
                        "away": away["team"]["displayName"],
                        "home_id": home["team"]["id"],
                        "away_id": away["team"]["id"],
                        "league": league, "date": date})
            except Exception:
                continue

def profile(team_id, side):
    games = sorted(history.get(team_id, []), key=lambda x: x["date"], reverse=True)
    sided = [g for g in games if g["side"] == side]
    chosen = sided[:10] if len(sided) >= 6 else games[:10]
    if len(chosen) < 6:
        return None
    # Mechi za karibuni zina uzito mkubwa zaidi
    weights = [1.5, 1.4, 1.3, 1.2, 1.1] + [1.0] * 5
    w = weights[:len(chosen)]
    return {
        "games": len(chosen), "list": chosen,
        "scored": sum(g["scored"] * x for g, x in zip(chosen, w)) / sum(w),
        "conceded": sum(g["conceded"] * x for g, x in zip(chosen, w)) / sum(w),
        "recent_total": sum(g["total"] for g in chosen[:5]) / 5,
    }

def rate(p, check):
    return (sum(1 for g in p["list"] if check(g)),
            sum(1 for g in p["list"][:5] if check(g)))

league_avg = {k: sum(v) / len(v) for k, v in league_goals.items() if len(v) >= 20}

def poisson(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)

analyzed = []
for f in fixtures:
    h, a = profile(f["home_id"], "home"), profile(f["away_id"], "away")
    if not h or not a:
        continue
    avg = league_avg.get(f["league"], 2.6)
    home_xg = (h["scored"] + a["conceded"]) / 2
    away_xg = (a["scored"] + h["conceded"]) / 2
    expected = 0.65 * (home_xg + away_xg) + 0.35 * avg
    expected *= 1 + 0.05 * ((h["recent_total"] + a["recent_total"]) / 2 - avg)
    expected = max(expected, 0.1)
    scale = expected / max(home_xg + away_xg, 0.1)
    hxg, axg = max(home_xg * scale, 0.05), max(away_xg * scale, 0.05)

    p_under05 = math.exp(-expected)
    p_under15 = math.exp(-expected) * (1 + expected)
    p_under25 = math.exp(-expected) * (1 + expected + expected ** 2 / 2)
    p_gg = (1 - math.exp(-hxg)) * (1 - math.exp(-axg))

    p_home = p_draw = p_away = 0
    for i in range(9):
        for j in range(9):
            prob = poisson(i, hxg) * poisson(j, axg)
            if i > j:
                p_home += prob
            elif i == j:
                p_draw += prob
            else:
                p_away += prob

    analyzed.append({**f, "h": h, "a": a, "expected": expected,
                     "hxg": hxg, "axg": axg,
                     "p_over05": 1 - p_under05, "p_under05": p_under05,
                     "p_over15": 1 - p_under15, "p_under15": p_under15,
                     "p_over25": 1 - p_under25, "p_under25": p_under25,
                     "p_gg": p_gg, "p_nogg": 1 - p_gg,
                     "p_1x": p_home + p_draw, "p_x2": p_away + p_draw,
                     "p_12": p_home + p_away})

print("Mechi zilizochambuliwa:", len(analyzed))

def pick_top(candidates, count):
    chosen, used = [], set()
    for f in candidates:
        if f["home_id"] in used or f["away_id"] in used:
            continue
        chosen.append(f)
        used.update([f["home_id"], f["away_id"]])
        if len(chosen) == count:
            break
    return chosen

def make_section(over_key, under_key, over_label, under_label, check_over,
                 count, a_prob, b_prob, a_rate, b_rate):
    result = []
    for f in analyzed:
        if f[over_key] >= f[under_key]:
            tip, p, check = over_label, f[over_key], check_over
        else:
            tip, p = under_label, f[under_key]
            check = lambda g, c=check_over: not c(g)
        h_rate, h_recent = rate(f["h"], check)
        a_r, a_recent = rate(f["a"], check)
        if p >= a_prob and h_rate >= a_rate and a_r >= a_rate and h_recent >= 3 and a_recent >= 3:
            tier = "A"
        elif p >= b_prob and h_rate >= b_rate and a_r >= b_rate:
            tier = "B"
        else:
            continue  # Dhaifu, haipostiwi
        result.append({**f, "tip": tip, "probability": p, "tier": tier,
                       "h_rate": h_rate, "a_rate": a_r,
                       "h_recent": h_recent, "a_recent": a_recent})
    return pick_top(sorted(result, key=lambda x: (x["tier"], -x["probability"])), count)

goals05 = make_section("p_over05", "p_under05", "Over 0.5", "Under 0.5",
                       lambda g: g["total"] >= 1, 5, 0.92, 0.88, 9, 8)
goals15 = make_section("p_over15", "p_under15", "Over 1.5", "Under 1.5",
                       lambda g: g["total"] >= 2, 7, 0.78, 0.72, 7, 6)
goals25 = make_section("p_over25", "p_under25", "Over 2.5", "Under 2.5",
                       lambda g: g["total"] >= 3, 4, 0.68, 0.60, 7, 6)
gg = make_section("p_gg", "p_nogg", "GG", "No GG",
                  lambda g: g["scored"] > 0 and g["conceded"] > 0,
                  4, 0.62, 0.56, 7, 6)

dc_list = []
for f in analyzed:
    options = [("1X", f["p_1x"]), ("X2", f["p_x2"]), ("12", f["p_12"])]
    tip, p = max(options, key=lambda x: x[1])
    if p < 0.78:
        continue  # Dhaifu kwa accumulator
    dc_list.append({**f, "tip": tip, "probability": p,
                    "tier": "A" if p >= 0.85 else "B",
                    "h_rate": 0, "a_rate": 0, "h_recent": 0, "a_recent": 0})
accumulator = pick_top(sorted(dc_list, key=lambda x: (x["tier"], -x["probability"])), 5)
if len(accumulator) < 3:
    accumulator = []
combined = 1
for p in accumulator:
    combined *= p["probability"]

for name, lst in [("0.5", goals05), ("1.5", goals15), ("2.5", goals25),
                  ("GG", gg), ("Accumulator", accumulator)]:
    print(name, len(lst), [(p["tier"], p["tip"], round(p["probability"] * 100)) for p in lst])

def dump(lst):
    return [{"home": p["home"], "away": p["away"], "league": p["league"],
             "time": p["date"].strftime("%d/%m %H:%M"), "tier": p["tier"],
             "tip": p["tip"], "probability": round(p["probability"] * 100)}
            for p in lst]

with open("picks.json", "w") as fh:
    json.dump({"date": now.strftime("%d/%m/%Y"),
               "goals05": dump(goals05), "goals15": dump(goals15),
               "goals25": dump(goals25), "gg": dump(gg),
               "accumulator": dump(accumulator),
               "combined": round(combined * 100) if accumulator else 0,
               "combined_odds": round(1 / combined, 2) if accumulator else 0},
              fh, ensure_ascii=False, indent=2)

token = os.environ.get("TELEGRAM_BOT_TOKEN")

def send(text):
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": "@mpira_colab_254", "text": text}, timeout=20)
    print("Telegram:", r.status_code, r.text[:200])

def section_text(title, lst, show_rates=True):
    lines = [f"{title} - {now.strftime('%d/%m/%Y')}", ""]
    if not lst:
        lines.append("Hakuna mechi iliyopita uchambuzi wetu leo. Hatupost picks dhaifu.")
    for i, p in enumerate(lst, 1):
        lines.append(f"{i}. [{p['tier']}] {p['home']} vs {p['away']}")
        lines.append(f"   {p['league']} | {p['date'].strftime('%d/%m %H:%M')}")
        lines.append(f"   ✅ Tip: {p['tip']} ({round(p['probability'] * 100)}%)")
        if show_rates:
            lines.append(f"   Sababu: {p['tip']} {p['h_rate']}/{p['h']['games']} + {p['a_rate']}/{p['a']['games']} | Mwisho 5: {p['h_recent']}/5 + {p['a_recent']}/5")
            lines.append(f"   Goals zinazotarajiwa: {p['expected']:.2f} ({p['hxg']:.2f} - {p['axg']:.2f})")
    lines.append("@mpira_colab_254")
    return "\n".join(lines)

if token:
    send(section_text("⚽ OVER/UNDER 0.5 FULL TIME - TOP 5", goals05))
    send(section_text("🔥 OVER/UNDER 1.5 FULL TIME - TOP 7", goals15))
    send(section_text("🎯 OVER/UNDER 2.5 FULL TIME - TOP 4", goals25))
    send(section_text("🥅 GG / NO GG FULL TIME - TOP 4", gg))
    acc = section_text("🏆 ACCUMULATOR OF THE DAY - DOUBLE CHANCE", accumulator, False)
    if accumulator:
        acc += f"\n\nCombined probability: {round(combined * 100)}%"
        acc += f"\nOdds zinazokadiriwa: {round(1 / combined, 2)}"
    send(acc)
