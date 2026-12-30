import requests

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}

candidates = {
    808: "Egypt?",
    955: "Saudi?",
    937: "Morocco?",
    1166: "Tunisia?",
    1165: "Algeria?",
    185: "Greece?",
    238: "Portugal?",
}

for tid, guess in candidates.items():
    for base in ("https://www.sofascore.com/api/v1", "https://api.sofascore.com/api/v1"):
        try:
            r = requests.get(f"{base}/unique-tournament/{tid}", headers=headers, timeout=20)
            print(guess, tid, base.split("/")[2], r.status_code, r.text[:200])
            if r.status_code == 200:
                break
        except Exception as e:
            print(guess, tid, "imeshindwa", e)

try:
    r = requests.get("https://www.sofascore.com/api/v1/search/all",
                     params={"q": "Egyptian Premier League"}, headers=headers, timeout=20)
    print("Search:", r.status_code, r.text[:500])
except Exception as e:
    print("Search imeshindwa", e)
