from hashlib import shake_256

Λ = 16
D = 32

def G(seed):
    out = shake_256(seed).digest(2 * Λ + 2)
    return out[:Λ], out[2 * Λ] & 1, out[Λ:2 * Λ], out[2 * Λ + 1] & 1

def xor(a, b):
    return bytes(u ^ v for u, v in zip(a, b))

def gen(alpha, beta, root0, root1):

    s = [root0, root1]
    t = [0, 1]
    cws = []

    for i in range(D):
        keep = (alpha >> (D - 1 - i)) & 1
        sL, tL, sR, tR = zip(G(s[0]), G(s[1]))

        s_cw = xor(sL[0], sL[1]) if keep else xor(sR[0], sR[1])
        t_cw = (tL[0] ^ tL[1] ^ keep ^ 1, tR[0] ^ tR[1] ^ keep)
        cws.append((s_cw, t_cw[0], t_cw[1]))

        ns, nt = (sR, tR) if keep else (sL, tL)
        for b in (0, 1):
            s[b] = xor(ns[b], s_cw) if t[b] else ns[b]
            t[b] = nt[b] ^ (t[b] & t_cw[keep])

    cw_final = xor(xor(beta, s[0]), s[1])
    return (root0, cws, cw_final), (root1, cws, cw_final)


def evaluate(party, key, inp):
    root, cws, cw_final = key
    s, t = root, party

    for i in range(D):
        sL, tL, sR, tR = G(s)
        s_cw, tL_cw, tR_cw = cws[i]
        if (inp >> (D - 1 - i)) & 1:
            ns, nt, t_cw = sR, tR, tR_cw
        else:
            ns, nt, t_cw = sL, tL, tL_cw
        s, t = (xor(ns, s_cw) if t else ns), nt ^ (t & t_cw)

    return xor(s, cw_final) if t else s