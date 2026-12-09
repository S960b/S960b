W = 64
L_TAPS = (0, 1, 3, 4)
F_TAPS = (0, 13, 27, 42, 58)
F_TT = 0xF8898537


def f(taps):
    i = 0
    for b in taps:
        i = (i << 1) | b
    return (F_TT >> i) & 1

# I like PRNGs :)
class PRNG:
    def __init__(self, state):
        assert len(state) == W
        self.s = list(state)

    def clock(self):
        z = f([self.s[i] for i in F_TAPS])
        sus = 0
        for i in L_TAPS:
            sus ^= self.s[i]
        self.s = self.s[1:] + [sus]
        return z

    def getbits(self, n):
        return [self.clock() for _ in range(n)]

    def getint(self, n):
        v = 0
        for b in self.getbits(n):
            v = (v << 1) | b
        return v

    def getbytes(self, n):
        return self.getint(8 * n).to_bytes(n, "big")
