import requests, time, statistics

SERV = "http://HOST:PORT"


def check(pat, n=3):
    vals = []
    for _ in range(n):
        ok = False
        for att in range(4):
            try:
                r = requests.post(SERV + "/check", json={"pattern": pat}, timeout=25)
                if r.status_code == 200:
                    vals.append(float(r.json()["elapsed_ms"]))
                    ok = True
                    break
            except Exception:
                time.sleep(0.3)
        time.sleep(0.1)
    return statistics.median(vals) if vals else None


# РџСЂРѕРІРµСЂСЏРµРј РїРѕР·РёС†РёСЋ 0 Рё 1 СЂР°Р·Р»РёС‡РЅС‹РјРё РЅР°Р±РѕСЂР°РјРё, С‡С‚РѕР±С‹ РїРѕРЅСЏС‚СЊ РєР°Рє СЂР°Р±РѕС‚Р°РµС‚ С‚Р°Р№РјРёРЅРі
tests = {
    "pos0_single_0": "^(?=.{0}[0])(?:[0-9a-f]+)+$",
    "pos0_single_f": "^(?=.{0}[f])(?:[0-9a-f]+)+$",
    "pos0_lo": "^(?=.{0}[01234567])(?:[0-9a-f]+)+$",
    "pos0_hi": "^(?=.{0}[89abcdef])(?:[0-9a-f]+)+$",
    "pos1_lo": "^(?=.{1}[01234567])(?:[0-9a-f]+)+$",
    "pos1_hi": "^(?=.{1}[89abcdef])(?:[0-9a-f]+)+$",
    "full": "^(?:[0-9a-f]+)+$",
}

for name, pat in tests.items():
    t = check(pat)
    print("%-12s %s" % (name, ("%.2f ms" % t) if t is not None else "None"))
