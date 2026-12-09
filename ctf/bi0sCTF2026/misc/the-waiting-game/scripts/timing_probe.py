import requests, time

s = requests.Session()
URL = "http://HOST:PORT"

# 1) РћР±С‹С‡РЅС‹Р№ (Р±С‹СЃС‚СЂС‹Р№) Р·Р°РїСЂРѕСЃ вЂ” РІСЃСЏ СЃС‚СЂРѕРєР° С€РµСЃС‚РЅР°РґС†Р°С‚РµСЂРёС‡РЅР°СЏ, РЅРёС‡РµРіРѕ Р»РёС€РЅРµРіРѕ
pats = {
    "wrong_quick": "^(?:[0-9a-f]+)+$",
    "unmatched_quad": "^(?=.0[89abcdef])(?:[0-9a-f]+)+$",
    "matched_quad": "^(?=.0[01234567])(?:[0-9a-f]+)+$",
}

for name, pat in pats.items():
    times = []
    for i in range(5):
        try:
            r = s.post(URL + "/check", json={"pattern": pat}, timeout=30)
            j = r.json()
            times.append(float(j["elapsed_ms"]))
        except Exception as e:
            print(name, "ERR", repr(e)[:120])
            break
        time.sleep(0.3)
    if times:
        print(name, "times_ms", ["%.3f" % t for t in times], "remaining", j.get("requests_remaining"))

# 2) submit СЃ В«РЅСѓР»РµРІРѕР№В» РіРёРїРѕС‚РµР·РѕР№: РїРѕСЃРјРѕС‚СЂРёРј С„РѕСЂРјР°С‚ РѕС‚РІРµС‚Р° (РІРґСЂСѓРі РѕС€РёР±РєР° РІРјРµСЃС‚Рѕ РїСЂР°РІРёР»СЊРЅРѕРіРѕ)
try:
    r = s.post(URL + "/submit", json={"guess": "0" * 18}, timeout=30)
    print("submit response:", r.status_code, repr(r.text[:300]))
except Exception as e:
    print("submit err", repr(e)[:200])
