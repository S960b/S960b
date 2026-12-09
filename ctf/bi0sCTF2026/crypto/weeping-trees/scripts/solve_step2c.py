import os
import json, time, itertools
import sympy as sp

RHO = 1016
with open(os.path.join(BASE, "server_data.json")) as fp:
    d = json.load(fp)
T = [int(d["tokens"][str(i)]["token"], 16) for i in range(24)]
n = len(T)
T0 = T[0]


def qs_from_q0(q0):
    qs = []
    for i in range(n):
        q = (q0 * T[i] + T0 // 2) // T0
        if not ((1 << 127) <= q < (1 << 128)):
            return None
        qs.append(q)
    return qs


def mod_interval(qs):
    lo, hi = 0, None
    for i in range(n):
        l = (T[i] - (1 << RHO)) // qs[i] + 1
        h = T[i] // qs[i]
        lo = max(lo, l)
        hi = h if hi is None else min(hi, h)
    if hi is None or lo > hi:
        return None
    return lo, hi


def try_q0(q0):
    if not ((1 << 127) <= q0 < (1 << 128)):
        return None
    qs = qs_from_q0(q0)
    if not qs:
        return None
    iv = mod_interval(qs)
    if not iv:
        return None
    return qs, iv


# РЎС…РµРјР°: СЂРµС€С‘С‚РєР° СЂР°Р·РјРµСЂРЅРѕСЃС‚Рё n+1:
# СЃС‚СЂРѕРєРё: [S*T_i, 0..] Рё [0,...,0, 1]? -> РїРѕСЃС‚СЂРѕРёРј РєР»Р°СЃСЃРёС‡РµСЃРєРёР№ CVP-РїРѕРґРѕР±РЅС‹Р№ Р±Р°Р·РёСЃ
for S_bits in (127, 128, 130, 134, 140):
    S = 1 << S_bits
    rows = []
    rows.append([T0] + [S * T[i] for i in range(1, n)])
    for j in range(1, n):
        r = [0] * n
        r[j] = -S * T0
        rows.append(r)
    # РґРѕРї. СЃС‚СЂРѕРєР°, С‡С‚РѕР±С‹ РЅР°РїСЂР°РІР»РµРЅРёРµ (1,0,...,0) Р±С‹Р»Рѕ РґРѕСЃС‚СѓРїРЅРѕ
    M = sp.Matrix(rows)
    try:
        R = M.lll(delta=sp.Rational(99, 100))
    except Exception as e:
        print("lll fail", e); continue
    for idx in range(R.rows):
        vec = [int(R[idx, j]) for j in range(n)]
        for cand in {vec[0] // T0, (vec[0] + T0 // 2) // T0}:
            r = try_q0(cand)
            if r:
                qs, (lo, hi) = r
                print("HIT S_bits", S_bits, "row", idx, "q0", str(cand)[:20], "MOD width bits", (hi - lo).bit_length())
                json.dump({"q": qs, "lo": str(lo), "hi": str(hi)},
                          open(os.path.join(BASE, "qs_recovered.json"), "w"))
                raise SystemExit
    print("S_bits", S_bits, "no hit")
print("failed")



