import hashlib

_M = 0xFFFFFFFF
_INIT = 0x43524E53
_ST = [(3096507783, 24, 14, 55630), (4209941527, 25, 13, 61631), (3799989677, 5, 8, 11345), (2990314313, 11, 4, 57299), (1819402633, 24, 7, 7844), (3768532149, 19, 4, 38116)]


def _rotl(x, n):
    return ((x << n) | (x >> (32 - n))) & _M


def _step(s, rune, i, k, r):
    x = (s ^ (((rune + 1) * k) & _M)) & _M
    x = _rotl(x, r)
    x = (x * 0x9E3779B1 + i + 1) & _M
    return x ^ (x >> 15)


class Grimoire:
    def __init__(self):
        self.s = _INIT
        self.stage = 0
        self.log = bytearray()

    def feed(self, rune):
        if self.stage >= len(_ST):
            return False
        k, r, sh, t = _ST[self.stage]
        s = _step(self.s, rune & 0xFF, self.stage, k, r)
        if ((s >> sh) & 0xFFFF) != t:
            return False
        self.s = s
        self.log.append(rune & 0xFF)
        self.stage += 1
        return True

    def seal(self):
        if self.stage != len(_ST):
            return None
        state = self.s.to_bytes(4, "big")
        chronicle = hashlib.sha256(b"CHRONOS|" + bytes(self.log) + state).digest()[:16]
        seed = hashlib.sha256(chronicle + b"opmap").digest()[:4]
        return state, chronicle, seed


def recover(incantation_hex):
    try:
        runes = bytes.fromhex(incantation_hex.strip())
    except ValueError:
        return None
    g = Grimoire()
    for rune in runes:
        if not g.feed(rune):
            return None
    out = g.seal()
    if out is None:
        return None
    return ":".join(b.hex() for b in out)