import os
"""РџРѕР»РЅРѕРµ РІРѕСЃСЃС‚Р°РЅРѕРІР»РµРЅРёРµ: seed -> roots -> alpha/beta -> seal -> flag."""
import json
from hashlib import sha256, shake_256

SEED = 0x65CBC1A32B047B43
W = 64
L_TAPS = (0, 1, 3, 4)
F_TAPS = (0, 13, 27, 42, 58)
F_TT = 0xF8898537
LAMBDA = 16
DEPTH = 32
N_FLAGGED, N_HIDDEN = 24, 48
TOTAL = N_FLAGGED + N_HIDDEN
BASE = os.path.dirname(os.path.abspath(__file__))


def f_bits(bits):
    idx = 0
    for b in bits:
        idx = (idx << 1) | int(b)
    return (F_TT >> idx) & 1


class PRNG:
    def __init__(self, seed):
        self.state = [(seed >> i) & 1 for i in reversed(range(W))]

    def clock(self):
        out = f_bits(self.state[i] for i in F_TAPS)
        fb = 0
        for i in L_TAPS:
            fb ^= self.state[i]
        self.state = self.state[1:] + [fb]
        return out

    def getint(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | self.clock()
        return v

    def getbytes(self, n):
        return self.getint(8 * n).to_bytes(n, "big")


def G(seed):
    out = shake_256(seed).digest(2 * LAMBDA + 2)
    return out[:LAMBDA], out[2 * LAMBDA] & 1, out[LAMBDA:2 * LAMBDA], out[2 * LAMBDA + 1] & 1


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


data = json.load(open(BASE + r"\server_data.json"))
enc = bytes.fromhex(data["enc"])
keys = data["keys"]

rng = PRNG(SEED)
echoes = [rng.getint(40) for _ in range(24)]
print("echoes ok:", [e >> 8 for e in echoes][:4])

# roots
roots = []
for i in range(TOTAL):
    r0 = shake_256(rng.getbytes(LAMBDA)).digest(LAMBDA)
    r1 = shake_256(rng.getbytes(LAMBDA)).digest(LAMBDA)
    roots.append((r0, r1))

msgs = []
bad = 0
for i in range(TOTAL):
    key = keys[str(i)]["key"]
    cws = key["cws"]
    cwf = bytes.fromhex(key["cw_last"])
    root0, root1 = roots[i]

    s = [root0, root1]
    t = [0, 1]
    alpha = 0
    consistent = True

    for lvl in range(DEPTH):
        scw = bytes.fromhex(cws[lvl][0])
        tl_cw = cws[lvl][1]
        tr_cw = cws[lvl][2]
        g0 = G(s[0]); g1 = G(s[1])
        sL0, tL0, sR0, tR0 = g0
        sL1, tL1, sR1, tR1 = g1

        keep_a = tl_cw ^ tL0 ^ tL1 ^ 1
        keep_b = tr_cw ^ tR0 ^ tR1
        if keep_a != keep_b:
            consistent = False
        keep = keep_a

        # verify both candidate xors
        if keep == 0:
            ok = (scw == xor(sR0, sR1)) and (tl_cw == (tL0 ^ tL1 ^ 1)) and (tr_cw == (tR0 ^ tR1))
        else:
            ok = (scw == xor(sL0, sL1)) and (tl_cw == (tL0 ^ tL1)) and (tr_cw == (tR0 ^ tR1 ^ 1))
        if not ok:
            bad += 1

        alpha = (alpha << 1) | keep

        ns0, nt0 = (sR0, tR0) if keep else (sL0, tL0)
        ns1, nt1 = (sR1, tR1) if keep else (sL1, tL1)
        tcw = tr_cw if keep else tl_cw
        s0n = xor(ns0, scw) if t[0] else ns0
        s1n = xor(ns1, scw) if t[1] else ns1
        t0n = nt0 ^ (t[0] & tcw)
        t1n = nt1 ^ (t[1] & tcw)
        s = [s0n, s1n]; t = [t0n, t1n]

    beta = xor(xor(cwf, s[0]), s[1])
    msgs.append(beta)
    if not consistent:
        print("inconsistent at voice", i)

print("cws structural failures:", bad)
print("msgs[0] =", msgs[0].hex(), " msgs[24] =", msgs[24].hex())

seal = sha256(b"".join(msgs[N_FLAGGED:])).digest()
mask = shake_256(seal).digest(len(enc))
flag = xor(enc, mask)
print("FLAG:", flag)
try:
    print("decoded:", flag.decode())
except Exception:
    pass

json.dump({"alpha_msgs": [m.hex() for m in msgs], "flag": flag.decode("latin-1")},
          open(BASE + r"\recovered.json", "w"))

