import os
import json, time, sys
from fractions import Fraction
import sympy as sp

RHO = 1016
with open(os.path.join(BASE, "server_data.json")) as fp:
    d = json.load(fp)
T = [int(d["tokens"][str(i)]["token"], 16) for i in range(24)]
n = len(T)
T0 = T[0]
S = 1 << 134

rows = []
rows.append([T0] + [S * T[i] for i in range(1, n)])
for j in range(1, n):
    row = [0] * n
    row[j] = -S * T0
    rows.append(row)

print("lattice", len(rows), "x", len(rows[0]))
print("entry bits", max(abs(x).bit_length() for row in rows for x in row))

M = sp.Matrix(rows)
t0 = time.time()
R = M.lll(delta=sp.Rational(99, 100))
print("LLL time %.1fs" % (time.time() - t0))

def check(q0):
    if q0 <= 0:
        return None
    qs = []
    for i in range(n):
        num = q0 * T[i]
        q = (num + T0 // 2) // T0
        if not (1 << 127) <= q < (1 << 128):
            return None
        if 64 * abs(q0 * T[i] - q * T0) >= T0:
            return None
        qs.append(q)
    # MOD interval check
    lo = 0
    hi = None
    for i in range(n):
        l = (T[i] - (1 << RHO)) // qs[i] + 1
        h = T[i] // qs[i]
        lo = max(lo, l)
        hi = h if hi is None else min(hi, h)
    if hi is None or lo > hi:
        return None
    return qs, lo, hi

found = []
for idx in range(R.rows):
    row = [int(R[idx, j]) for j in range(n)]
    if row[0] == 0:
        continue
    if row[0] % T0 != 0:
        # try to still get candidate from ratio
        continue
    q0 = row[0] // T0
    res = check(q0)
    if res:
        found.append((q0, res))
        print("CANDIDATE row", idx, "q0 bitlen", q0.bit_length(), "MOD lo..hi bits", res[1].bit_length(), res[2].bit_length())
        break

if not found:
    print("no candidate from direct rows; dumping row stats")
    for idx in range(min(6, R.rows)):
        row = [int(R[idx, j]) for j in range(n)]
        print(idx, "row0 bits", abs(row[0]).bit_length(), "divisible", row[0] % T0 == 0 if row[0] else None,
              "max bits", max(abs(x).bit_length() for x in row))
else:
    q0, (qs, lo, hi) = found[0]
    print("q0 =", q0)
    print("qs ok:", all((1 << 127) <= q < (1 << 128) for q in qs))
    print("MOD range width bits:", (hi - lo).bit_length())
    with open(os.path.join(BASE, "qs_recovered.json"), "w") as fp:
        json.dump({"q": qs, "q0": q0, "lo": str(lo), "hi": str(hi)}, fp)
    print("saved qs_recovered.json")



