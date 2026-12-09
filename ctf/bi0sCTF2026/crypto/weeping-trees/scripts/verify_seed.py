import os
import json

BASE = os.path.dirname(os.path.abspath(__file__))
SEED = 0x65CBC1A32B047B43

W = 64
L_TAPS = (0, 1, 3, 4)
F_TAPS = (0, 13, 27, 42, 58)
F_TT = 0xF8898537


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


eh = json.load(open(os.path.join(BASE, "echo_hi.json")))["echo_hi"]
print("my echo_hi (first 4):", eh[:4])

rng = PRNG(SEED)
echoes = [rng.getint(40) for _ in range(24)]
mine = [e >> 8 for e in echoes]
print("seed echo_hi (first 4):", mine[:4])
print("MATCH ALL 24:", mine == eh)
if mine != eh:
    for i,(a,b) in enumerate(zip(mine, eh)):
        if a!=b: print("diff at", i, a, b); break