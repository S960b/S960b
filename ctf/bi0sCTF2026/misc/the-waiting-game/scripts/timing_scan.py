import requests, time, statistics

URL = "http://HOST:PORT"


def check(pat):
    for attempt in range(4):
        try:
            r = requests.post(URL + "/check", json={"pattern": pat}, timeout=25)
            if r.status_code != 200:
                return None
            return float(r.json()["elapsed_ms"])
        except Exception:
            time.sleep(0.3)
    return None


# Р”Р»СЏ РєР°Р¶РґРѕР№ РїРѕР·РёС†РёРё p: РјРµРґР»РµРЅРЅРѕ Р»Рё, РµСЃР»Рё СЃРёРјРІРѕР» РІ [0-7] РёР»Рё РІ [89abcdef]
sets = {"lo": "01234567", "hi": "89abcdef"}
results = {}
for p in range(18):
    row = {}
    for name, chars in sets.items():
        pat = "^(?=.{%d}[%s])(?:[0-9a-f]+)+$" % (p, chars)
        times = []
        for _ in range(3):
            t = check(pat)
            if t is not None:
                times.append(t)
            time.sleep(0.15)
        row[name] = (times, statistics.median(times) if times else None)
    results[p] = row
    print("pos", p, {k: (v[1] if v[1] is not None else None) for k, v in row.items()}, flush=True)

print("DONE, remaining available:", check("^(?:[0-9a-f]+)+$"))
