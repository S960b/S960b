import hashlib, json
from py_ecc.optimized_bls12_381 import (
    G1, G2, Z1, Z2, add, multiply, neg, pairing, normalize,
    curve_order, FQ, FQ2, is_on_curve, is_inf,
    final_exponentiate as f_exp, b as B_COEFF,
)

R = curve_order
N = 16
OMEGA_N = pow(7, (R - 1) // N, R)
K1, K2 = 7, 13

assert pow(OMEGA_N, N, R) == 1 and pow(OMEGA_N, N // 2, R) != 1

def fsub(a, b): return (a - b) % R
def fmul(a, b): return (a * b) % R
def finv(a): return pow(a % R, -1, R)

def g1mul(n): return multiply(G1, n % R)
def g2mul(n): return multiply(G2, n % R)
def pt_add(P, Q):  return add(P, Q)
def pt_sub(P, Q):  return add(P, neg(Q))
def pt_smul(P, n): return multiply(P, n % R)

def multi_scale1(pairs):
    acc = Z1
    for P, s in pairs:
        if s % R:
            acc = add(acc, multiply(P, s % R))
    return acc

def enc_g1(P):
    x, y = normalize(P)
    return [hex(int(x)), hex(int(y))]

def dec_g1(h):
    x, y = int(str(h[0]), 16), int(str(h[1]), 16)
    return Z1 if x == 0 and y == 0 else (FQ(x), FQ(y), FQ.one())

def enc_g2(P):
    x, y = normalize(P)
    return [[hex(int(c)) for c in x.coeffs], [hex(int(c)) for c in y.coeffs]]

def dec_g2(h):
    x, y = [[int(str(c), 16) for c in p] for p in h]
    return Z2 if not any(x + y) else (FQ2(x), FQ2(y), FQ2.one())



class BadP(ValueError):
    pass

def dec_g1_strict(h):
    if not isinstance(h, (list, tuple)) or len(h) != 2:
        raise BadP("Expected [x_hex, y_hex]")
    try:
        x, y = int(str(h[0]), 16), int(str(h[1]), 16)
    except (TypeError, ValueError):
        raise BadP("Coords must be hex str")

    if x == 0 and y == 0:
        return Z1
    if not (0 <= x < FQ.field_modulus and 0 <= y < FQ.field_modulus):
        raise BadP("Coords outside the base field")

    P = (FQ(x), FQ(y), FQ.one())
    if not is_on_curve(P, B_COEFF):
        raise BadP("Point is not on the curve")
    if not is_inf(multiply(P, R)):
        raise BadP("Point is not in the prime-order subgroup")
    return P


class SRS:
    def __init__(self, g1_pows, g2_one, g2_tau):
        self.g1_pows = g1_pows
        self.g2_one = g2_one
        self.g2_tau = g2_tau

    @staticmethod
    def setup(dmax, tau):
        pw, cur = [], 1
        for _ in range(dmax + 1):
            pw.append(g1mul(cur))
            cur = cur * tau % R
        return SRS(pw, G2, g2mul(tau))

    def commit(self, coeffs):
        return multi_scale1([(self.g1_pows[i], c) for i, c in enumerate(coeffs)])

    def encode(self):
        return {"g1_pows": [enc_g1(P) for P in self.g1_pows],"g2_one": enc_g2(self.g2_one),"g2_tau": enc_g2(self.g2_tau)}

    @staticmethod
    def decode(d):
        return SRS([dec_g1(h) for h in d["g1_pows"]], dec_g2(d["g2_one"]), dec_g2(d["g2_tau"]))


VERIF_COMMS = ["qM", "qL", "qR", "qO", "qC", "Ssig1", "Ssig2", "Ssig3"]
PROOF_COMMS = ["a", "b", "c", "z", "tlo", "tmid", "thi"]
EVAL_NAMES = ["abar", "bbar", "cbar", "s1bar", "s2bar", "zwbar"]
SEL_LEN = 16
TOLL_LEN = 32


def decode_instance(out):
    srs = SRS.decode(out["srs"])
    C = {n: dec_g1(out["vk"][n]) for n in VERIF_COMMS}
    C.update({n: dec_g1(out["proof"][n]) for n in PROOF_COMMS})
    evals = {n: int(out["evals"][n], 16) for n in EVAL_NAMES}
    b = [int(x, 16) for x in out["toll"]]
    return srs, C, evals, b


def load_instance(path):
    with open(path) as f:
        return decode_instance(json.load(f))


def _g(P):
    if is_inf(P):
        return b"inf"
    return b"|".join(s.encode() for s in enc_g1(P))


class Transcript:
    LABEL = b"Did you look in the mirror?"

    def __init__(self):
        self._st = hashlib.sha256(self.LABEL)
        self._ctr = 0

    def absorb(self, *chunks):
        for c in chunks:
            self._st.update(c if isinstance(c, bytes) else str(c).encode())
            self._ctr += 1
        return self

    def fork(self):
        t = Transcript.__new__(Transcript)
        t._st = self._st.copy()
        t._ctr = self._ctr
        return t

    def challenge(self, label):
        h = self._st.copy()
        h.update(label)
        h.update(str(self._ctr).encode())
        return int.from_bytes(h.digest(), "little") % R

    def tag(self):
        h = self._st.copy()
        h.update(b"mirror-id")
        return h.hexdigest()[:16]


def challenges(C, evals, sel, W_zeta, W_zomega):
    vk = [_g(C[n]) for n in VERIF_COMMS]
    ev = [str(evals[n]).encode() for n in EVAL_NAMES]

    tr = Transcript()
    tr.absorb(*vk)
    tr.absorb(*[str(x).encode() for x in sorted(sel)])
    tr.absorb(_g(C["a"]), _g(C["b"]), _g(C["c"]))

    perm = tr.fork()
    perm.absorb(b"permutation")
    beta = perm.challenge(b"beta")
    gamma = perm.challenge(b"gamma")

    tr.absorb(beta, gamma, _g(C["z"]))
    alpha = tr.challenge(b"alpha")

    tr.absorb(alpha, _g(C["tlo"]), _g(C["tmid"]), _g(C["thi"]))
    zeta = tr.challenge(b"zeta")

    tr.absorb(zeta, *ev)
    nu = tr.challenge(b"nu")

    tr.absorb(nu)
    opening = tr.fork()
    opening.absorb(_g(W_zeta), _g(W_zomega))
    mu = tr.challenge(b"mu")

    return {"beta": beta, "gamma": gamma, "alpha": alpha, "zeta": zeta, "nu": nu, "mu": mu, "mirror_id": opening.tag()}


def selector_ok(srs, sel, C_pub):
    if len(sel) != SEL_LEN:
        return False
    if any(not (0 <= a < R) for a in sel):
        return False
    return normalize(srs.commit(sorted(sel))) == normalize(C_pub)


def linearization(C, evals, ch):
    beta, gamma, alpha, zeta = ch["beta"], ch["gamma"], ch["alpha"], ch["zeta"]
    ab, bb, cb = evals["abar"], evals["bbar"], evals["cbar"]
    s1, s2, zw = evals["s1bar"], evals["s2bar"], evals["zwbar"]

    zn = pow(zeta, N, R)
    zh = (zn - 1) % R
    L1 = zh * finv(N * (zeta - 1)) % R

    gate = list(zip(("qM", "qL", "qR", "qO", "qC"), (ab * bb % R, ab, bb, cb, 1)))

    grand_product = alpha * (ab + beta * zeta + gamma) * (bb + beta * K1 * zeta + gamma) * (cb + beta * K2 * zeta + gamma) % R
    sigma_term = alpha * (ab + beta * s1 + gamma) * (bb + beta * s2 + gamma) * beta * zw % R
    boundary = alpha * alpha * L1 % R

    permutation = [("z", (grand_product + boundary) % R), ("Ssig3", -sigma_term % R)]

    quotient = [(nm, -zh * pow(zn, i, R) % R) for i, nm in enumerate(("tlo", "tmid", "thi"))]

    return multi_scale1([(C[nm], scalar) for nm, scalar in gate + permutation + quotient])


ZETA_OPEN = [("r", None), ("a", "abar"), ("b", "bbar"), ("c", "cbar"), ("Ssig1", "s1bar"), ("Ssig2", "s2bar")]


def targets(C, evals, ch):
    zeta, nu, mu = ch["zeta"], ch["nu"], ch["mu"]
    zomega = fmul(zeta, OMEGA_N)
    r_comm = linearization(C, evals, ch)

    acc, p = Z1, 1
    for nm, evname in ZETA_OPEN:
        comm = r_comm if nm == "r" else C[nm]
        ev = 0 if evname is None else evals[evname]
        acc = pt_add(acc, pt_smul(pt_sub(comm, g1mul(ev)), p))
        p = fmul(p, nu)

    F_zeta = acc
    F_zomega = pt_sub(C["z"], g1mul(evals["zwbar"]))
    return F_zeta, F_zomega, zeta, zomega, mu


def verify(srs, C, evals, sel, W_zeta, W_zomega):
    ch = challenges(C, evals, sel, W_zeta, W_zomega)
    if not selector_ok(srs, sel, C["qL"]):
        return False, "selector", ch["mirror_id"]
    F_zeta, F_zomega, zeta, zomega, mu = targets(C, evals, ch)

    lhs = pt_add(W_zeta, pt_smul(W_zomega, mu))
    rhs = multi_scale1([(F_zeta, 1), (W_zeta, zeta), (F_zomega, mu), (W_zomega, fmul(mu, zomega))])

    L = f_exp(pairing(srs.g2_tau, lhs, final_exponentiate=False))
    Rr = f_exp(pairing(srs.g2_one, rhs, final_exponentiate=False))
    return L == Rr, "opening", ch["mirror_id"]
