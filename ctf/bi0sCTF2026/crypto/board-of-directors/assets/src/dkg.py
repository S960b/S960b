from functools import reduce
from hashlib import sha256
from secrets import randbelow, token_bytes
from Crypto.Cipher import AES
from Crypto.Hash import SHA256
from Crypto.Protocol.KDF import HKDF
from Crypto.Util.Padding import pad, unpad
from fastecdsa.curve import P256
from fastecdsa.point import Point

G = P256.G
q = P256.q


def blinders():
    seed = token_bytes(32)
    xb = HKDF(seed, 23, b"", SHA256, context=b"m/x")
    zb = HKDF(seed, 23, b"", SHA256, context=b"m/z")
    return int.from_bytes(xb, "big"), int.from_bytes(zb, "big")


def point_to_json(P):
    return [P.x, P.y]


def point_from_json(obj):
    if type(obj) is not list or len(obj) != 2:
        raise ValueError("point must be [x, y]")
    x, y = obj
    if type(x) is not int or type(y) is not int:
        raise ValueError("point coordinates must be integers")
    try:
        return Point(x, y, curve=P256)
    except ValueError:
        raise ValueError("point is not on curve") from None


def share_to_json(dsi):
    i = dsi["i"]
    Wi, ei, xi_pprime, zi_pprime = dsi["share"]
    return {
        "i": i,
        "share": {
            "Wi": point_to_json(Wi),
            "ei": ei,
            "xi_pprime": xi_pprime,
            "zi_pprime": zi_pprime,
        },
    }


def share_from_json(obj, N):
    i = obj["i"]
    if type(i) is not int or not 0 <= i < N:
        raise ValueError("invalid share index")
    share = obj["share"]
    Wi = point_from_json(share["Wi"])
    return {"i": i, "share": (Wi, share["ei"], share["xi_pprime"], share["zi_pprime"])}


class DKG:
    def __init__(self, N, t):
        self.N = N
        self.t = t

    class InvlalidDecryptionSharesError(Exception):
        def __init__(self, blame):
            self.blame = blame

        def __str__(self):
            return f"These shares are invalid: {self.blame}"

    def sharegen(self, e):
        coeffs = tuple(randbelow(q) for _ in range(self.t - 1))
        shares = tuple(
            (e + sum(c * pow(x, i + 1, q) for i, c in enumerate(coeffs))) % q
            for x in range(1, self.N + 1)
        )
        return shares

    def combineshare(self, dsis):
        indices = tuple(dsi["i"] for dsi in dsis)

        prod = lambda x: reduce(lambda x, y: (x * y) % q, x)

        O = G * 0
        for dsi in dsis:
            i = dsi["i"]
            Wi, _, _, _ = dsi["share"]
            li = prod(
                (m + 1) * pow((m + 1) - (i + 1), -1, q)
                for m in indices
                if (m + 1) != (i + 1)
            )
            O += li * Wi
        return O

    def keygen(self):
        x = randbelow(q)
        X = G * x
        xis = self.sharegen(x)
        zis = self.sharegen(0)
        Xis = {i: G * xis[i] for i in range(self.N)}
        Zis = {i: G * zis[i] for i in range(self.N)}
        pkc = {i: {"pub": (Xis[i], Zis[i])} for i in range(self.N)}
        skis = {i: {"i": i, "pri": (xis[i], zis[i])} for i in range(self.N)}
        return X, pkc, skis

    def encrypt(self, X, m, ad):
        r = randbelow(q)
        R = G * r
        U = X * r
        k = sha256(str((R, U)).encode()).digest()
        C = AES.new(k, AES.MODE_GCM)
        C.update(ad)
        nonce = C.nonce
        c, tag = C.encrypt_and_digest(pad(m, 32))
        r_prime = randbelow(q)
        R_prime = r_prime * G
        Y = int.from_bytes(
            sha256(str((R, R_prime, ad, c, nonce, tag)).encode()).digest()
        )
        Y = G * Y
        V = Y * r
        V_prime = Y * r_prime
        e = int.from_bytes(sha256(str((Y, V, V_prime)).encode()).digest()) % q
        r_pprime = (r_prime + r * e) % q
        return R, V, e, r_pprime, c, nonce, tag

    def decryptionsharegen(self, ski, ctxt, ad, dc):
        R, V, e, r_pprime, c, nonce, tag = ctxt
        i = ski["i"]
        xi, zi = ski["pri"]
        R_prime = r_pprime * G - e * R
        Y = (
            int.from_bytes(
                sha256(str((R, R_prime, ad, c, nonce, tag)).encode()).digest()
            )
            * G
        )
        V_prime = r_pprime * Y - e * V
        assert e == int.from_bytes(sha256(str((Y, V, V_prime)).encode()).digest()) % q
        Xi, Zi = xi * G, zi * G
        S = int.from_bytes(sha256(str((ad, dc, ctxt)).encode()).digest()) * G
        Wi = (xi * R) + (zi * S)
        xi_prime, zi_prime = blinders()
        Xi_prime = xi_prime * G
        Zi_prime = zi_prime * G
        Wi_prime = xi_prime * R + zi_prime * S
        ei = (
            int.from_bytes(
                sha256(
                    str((S, Xi, Zi, Wi, Xi_prime, Zi_prime, Wi_prime)).encode()
                ).digest()
            )
            % q
        )
        xi_pprime = (xi_prime + ei * xi) % q
        zi_pprime = (zi_prime + ei * zi) % q
        return {"i": i, "share": (Wi, ei, xi_pprime, zi_pprime)}

    def validatedecryptionshares(self, X, ctxt, ad, dc, dsis, pkc):
        R, _, _, _, _, _, _ = ctxt
        blame = []
        indices = [dsi["i"] for dsi in dsis]
        if len(set(indices)) != len(indices):
            raise self.InvlalidDecryptionSharesError(indices)

        for dsi in dsis:
            i = dsi["i"]
            Xi, Zi = pkc[i]["pub"]
            Wi, ei, xi_pprime, zi_pprime = dsi["share"]
            S = int.from_bytes(sha256(str((ad, dc, ctxt)).encode()).digest()) * G
            Xi_prime = xi_pprime * G - ei * Xi
            Zi_prime = zi_pprime * G - ei * Zi
            Wi_prime = xi_pprime * R + zi_pprime * S - ei * Wi
            expected = (
                int.from_bytes(
                    sha256(
                        str((S, Xi, Zi, Wi, Xi_prime, Zi_prime, Wi_prime)).encode()
                    ).digest()
                )
                % q
            )
            if ei != expected:
                blame.append(i)
        if blame:
            raise self.InvlalidDecryptionSharesError(blame)
        else:
            return True

    def decrypt(self, shares, ctxt, ad):
        R, _, _, _, c, nonce, tag = ctxt
        U = self.combineshare(shares)
        k = sha256(str((R, U)).encode()).digest()
        C = AES.new(k, AES.MODE_GCM, nonce=nonce)
        C.update(ad)
        m = unpad(C.decrypt_and_verify(c, tag), 32)
        return m


if __name__ == "__main__":
    D = DKG(10, 5)
    X, pkc, skis = D.keygen()
    ctxt = D.encrypt(X, b"hello", b"ad")
    dsis = [D.decryptionsharegen(skis[i], ctxt, b"ad", b"dc") for i in range(len(skis))]

    for dsi in dsis:
        _, ei, xi_pprime, _ = dsi["share"]

    # dsis[2]["share"] = (dsis[2]["share"][0]*2,) + dsis[2]["share"][1:]
    # dsis[9]["share"] = (dsis[9]["share"][0]*2,) + dsis[9]["share"][1:]
    # dsis[0]["share"] = (dsis[0]["share"][0]*2,) + dsis[0]["share"][1:]

    if D.validatedecryptionshares(X, ctxt, b"ad", b"dc", dsis, pkc):
        print(D.decrypt(dsis[: D.t], ctxt, b"ad"))
