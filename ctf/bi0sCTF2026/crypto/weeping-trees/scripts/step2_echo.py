import os
import json

RHO = 1016
BASE = os.path.dirname(os.path.abspath(__file__))

with open(BASE + r"\server_data.json") as fp:
    d = json.load(fp)
with open(BASE + r"\qs_recovered.json") as fp:
    qd = json.load(fp)

q = qd["q"]
lo, hi = int(qd["lo"]), int(qd["hi"])
T = [int(d["tokens"][str(i)]["token"], 16) for i in range(24)]

print("q bitlens:", {x.bit_length() for x in q})
print("MOD interval width bits:", (hi - lo).bit_length())

# РїСЂРѕРІРµСЂРєР°: РґР»СЏ РєР°Р¶РґРѕРіРѕ q_i РёРЅС‚РµСЂРІР°Р» MOD РґРѕР»Р¶РµРЅ СЃРѕРІРїР°СЃС‚СЊ
for i in range(3):
    print(i, "q>>95 & 0xffffffff =", (q[i] >> 95) & 0xFFFFFFFF)

# РёР·РІР»РµС‡РµРЅРёРµ РёР·РІРµСЃС‚РЅС‹С… Р±РёС‚РѕРІ СЌС…Р°
echo_hi = [(x >> 95) & 0xFFFFFFFF for x in q]
echoes = [v << 8 for v in echo_hi]  # 40-Р±РёС‚РЅС‹Рµ, РјР»Р°РґС€РёРµ 8 Р±РёС‚ РЅРµРёР·РІРµСЃС‚РЅС‹

json.dump({"echo_hi": echo_hi, "q": q}, open(BASE + r"\echo_hi.json", "w"))
print("saved echo_hi.json")
print("first echoes (hi only):", [hex(v) for v in echo_hi[:4]])

