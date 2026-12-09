import os
"""Р­С‚Р°Рї 3, СЂРµР·РµСЂРІРЅС‹Р№ РїСѓС‚СЊ: GF(2)-Р»РёРЅРµР°СЂРёР·Р°С†РёСЏ СЃ СѓРіР°РґС‹РІР°РЅРёРµРј.

РљР»СЋС‡: СЃРѕСЃС‚РѕСЏРЅРёРµ РЅР° С‚Р°РєС‚Рµ t = L^t * seed (Р»РёРЅРµР№РЅРѕ). Р’С‹С…РѕРґ z_t = f(X_t) РіРґРµ
X_t = (a1.seed, a2.seed, ..., a5.seed) вЂ” 5 Р»РёРЅРµР№РЅС‹С… С„РѕСЂРј.

Р›РёРЅРµР°СЂРёР·Р°С†РёСЏ РїРѕ РјРѕРЅРѕРјР°Рј СЃС‚РµРїРµРЅРё 1 Рё 2 РѕС‚ РјРѕРЅРѕРјРѕРІ-С„РѕСЂРј РќР• СЂР°Р±РѕС‚Р°РµС‚,
РїРѕСЌС‚РѕРјСѓ РёСЃРїРѕР»СЊР·СѓРµРј РґСЂСѓРіРѕР№ РїСЂРёС‘Рј: РїРµСЂРµР±РѕСЂ РїРѕСЃР»РµРґРЅРёС… Р±РёС‚.

РќР°РїРёС€РµРј СѓСЃРєРѕСЂРµРЅРЅС‹Р№ SAT: РёРЅРєСЂРµРјРµРЅС‚Р°Р»СЊРЅС‹Р№, СЃ С„РёРєСЃРёСЂРѕРІР°РЅРЅС‹Рј РїРѕСЂСЏРґРєРѕРј РїРµСЂРµРјРµРЅРЅС‹С…
Рё РїСЂРѕРїР°РіР°С†РёРµР№ РїРѕ РєР»Р°СѓР·Р°Рј С‡РµСЂРµР· СЃРїРёСЃРєРё РІС…РѕР¶РґРµРЅРёР№ (РЅРµ РїРѕР»РЅС‹Р№ РїРµСЂРµР±РѕСЂ РєР»Р°СѓР·).
"""
import json, time, sys

F_TT = 0xF8898537
F_TAPS = (0, 13, 27, 42, 58)
L_TAPS = (0, 1, 3, 4)
W = 64
ECHO, NBITS = 40, 24
TOTAL = ECHO * NBITS
BASE = os.path.dirname(os.path.abspath(__file__))


def fval(bits):
    i = 0
    for b in bits:
        i = (i << 1) | b
    return (F_TT >> i) & 1


def anf_monomials():
    tt = [fval([(v >> (4 - k)) & 1 for k in range(5)]) for v in range(32)]
    a = tt[:]
    for i in range(5):
        for v in range(32):
            if v & (1 << i):
                a[v] ^= a[v ^ (1 << i)]
    return [[i for i in range(5) if v >> i & 1] for v in range(32) if a[v]]


class CNF2:
    def __init__(self):
        self.n = 0
        self.cl = []

    def new(self):
        self.n += 1
        return self.n

    def add(self, *l):
        self.cl.append(tuple(l))

    def AND(self, a, b):
        v = self.new()
        self.add(-v, a); self.add(-v, b); self.add(v, -a, -b)
        return v

    def AND3(self, a, b, c):
        return self.AND(self.AND(a, b), c)

    def XOR(self, a, b):
        v = self.new()
        self.add(-a, -b, v); self.add(a, b, v)
        self.add(a, -b, -v); self.add(-a, b, -v)
        return v

    def NOT(self, a):
        v = self.new()
        self.add(-v, -a); self.add(v, a)
        return v


def build(known):
    s = CNF2()
    seed = [s.new() for _ in range(W)]
    shape = anf_monomials()
    const = any(len(m) == 0 for m in shape)
    shape = [m for m in shape if m]
    state = seed[:]
    outs = []
    for step in range(TOTAL):
        taps = [state[i] for i in F_TAPS]
        terms = []
        for m in shape:
            if len(m) == 1:
                terms.append(taps[m[0]])
            elif len(m) == 2:
                terms.append(s.AND(taps[m[0]], taps[m[1]]))
            else:
                terms.append(s.AND3(taps[m[0]], taps[m[1]], taps[m[2]]))
        acc = terms[0]
        for t in terms[1:]:
            acc = s.XOR(acc, t)
        if const:
            acc = s.NOT(acc)
        outs.append(acc)
        fb = state[0]
        for i in L_TAPS[1:]:
            fb = s.XOR(fb, state[i])
        state = state[1:] + [fb]
    for step, v in enumerate(outs):
        if step in known:
            s.add(v if known[step] else -v)
    return s, seed


class Solver2:
    def __init__(self, n, clauses):
        self.n = n
        self.cl = clauses
        self.occ = [[] for _ in range(n + 1)]
        for idx, c in enumerate(clauses):
            for lit in c:
                self.occ[abs(lit)].append(idx)

    def solve(self):
        n = self.n
        assign = [0] * (n + 1)
        self.clauses = self.cl
        sys.setrecursionlimit(10000)

        def prop():
            while True:
                forced = None
                for c in self.clauses:
                    cnt = 0; last = 0; sat = False
                    for lit in c:
                        a = assign[abs(lit)]
                        if a == 0:
                            cnt += 1; last = lit
                        elif (a == 1) == (lit > 0):
                            sat = True; break
                    if sat:
                        continue
                    if cnt == 0:
                        return False
                    if cnt == 1:
                        forced = last
                        a = 1 if forced > 0 else -1
                        if assign[abs(forced)] == 0:
                            assign[abs(forced)] = a
                            break
                        elif assign[abs(forced)] != a:
                            return False
                if forced is None:
                    return True

        def dpll():
            if not prop():
                return False
            pick = 0
            for v in range(1, n + 1):
                if assign[v] == 0:
                    pick = v; break
            if pick == 0:
                return True
            snap = assign[:]
            for want in (1, -1):
                assign[pick] = want
                if dpll():
                    return True
                assign[:] = snap
            return False

        ok = dpll()
        return assign if ok else None


def verify(seed_val, known):
    state = [(seed_val >> (W - 1 - i)) & 1 for i in range(W)]
    for step in range(TOTAL):
        z = fval([state[i] for i in F_TAPS])
        if step in known and z != known[step]:
            return False
        sus = 0
        for i in L_TAPS:
            sus ^= state[i]
        state = state[1:] + [sus]
    return True


def main():
    with open(BASE + r"\echo_hi.json") as fp:
        eh = json.load(fp)["echo_hi"]
    known = {}
    for i, hi in enumerate(eh):
        for b in range(32):
            known[i * ECHO + b] = (hi >> (31 - b)) & 1
    print("known:", len(known))
    t0 = time.time()
    s, seed = build(known)
    print("vars", s.n, "clauses", len(s.cl), "%.1fs" % (time.time() - t0))
    sol = Solver2(s.n, s.cl)
    t0 = time.time()
    model = sol.solve()
    print("solve %.1fs" % (time.time() - t0), bool(model))
    if model:
        val = 0
        for v in seed:
            val = (val << 1) | (1 if model[v] == 1 else 0)
        print("seed", hex(val), "verify", verify(val, known))
        json.dump({"seed": val}, open(BASE + r"\seed.json", "w"))


if __name__ == "__main__":
    main()

