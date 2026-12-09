import os
import json, time, itertools
import sympy as sp

RHO = 1016
with open(os.path.join(BASE, "server_data.json")) as fp:
    d = json.load(fp)
T = [int(d["tokens"][str(i)]["token"], 16) for i in range(24)]
n = len(T)
T0 = T[0]
S = 1 << 134

rows = [[T0] + [S * T[i] for i in range(1, n)]]
for j in range(1, n):
    row = [0] * n
    row[j] = -S * T0
    rows.append(row)

M = sp.Matrix(rows)
t0 = time.time()
R = M.lll(delta=sp.Rational(99, 100))
print("LLL %.1fs" % (time.time() - t0))

def qs_from_q0(q0):
    qs = []
    for i in range(n):
        q = (q0 * T[i] + T0 // 2) // T0
        if not ((1 << 127) <= q < (1 << 128)):
            return None
        qs.append(q)
    return qs

def mod_interval(qs):
    lo = 0
    hi = None
    for i in range(n):
        l = (T[i] - (1 << RHO)) // qs[i] + 1
        h = T[i] // qs[i]
        lo = max(lo, l)
        hi = h if hi is None else min(hi, h)
    if hi is None or lo > hi:
        return None
    return lo, hi

def try_row(vec, tag):
    a0 = int(vec[0])
    if a0 == 0:
        return None
    # candidate q0 proportional: q0 = a0 / gcd-ish; try a0 // T0 and nearby
    for cand in {a0 // T0, (a0 + T0 // 2) // T0, a0}:
        if cand < (1 << 127) or cand >= (1 << 128):
            continue
        qs = qs_from_q0(cand)
        if qs and mod_interval(qs):
            lo, hi = mod_interval(qs)
            print("HIT", tag, "q0=", cand)
            return qs, lo, hi
    return None

# РїСЂРѕРІРµСЂРёРј РІСЃРµ СЃС‚СЂРѕРєРё
for idx in range(R.rows):
    vec = [int(R[idx, j]) for j in range(n)]
    r = try_row(vec, f"row{idx}")
    if r:
        qs, lo, hi = r
        json.dump({"q": qs, "lo": str(lo), "hi": str(hi)},
                  open(os.path.join(BASE, "qs_recovered.json"), "w"))
        print("MOD width bits", (hi - lo).bit_length())
        raise SystemExit

print("rows alone failed; trying small combinations")
for i, j in itertools.combinations(range(min(8, R.rows)), 2):
    for sgn in (1, -1):
        vec = [int(R[i, k]) + sgn * int(R[j, k]) for k in range(n)]
        r = try_row(vec, f"row{i}{sgn:+d}row{j}")
        if r:
            qs, lo, hi = r
            json.dump({"q": qs, "lo": str(lo), "hi": str(hi)},
                      open(os.path.join(BASE, "qs_recovered.json"), "w"))
            print("MOD width bits", (hi - lo).bit_length())
            raise SystemExit
print("none")



