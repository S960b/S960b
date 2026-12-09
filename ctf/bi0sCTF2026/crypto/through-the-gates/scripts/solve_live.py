import socket, json, time, itertools, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets_src"))
import kzg
from kzg import R, OMEGA_N, SEL_LEN, decode_instance, multi_scale1, normalize
from fractions import Fraction
from lll import lll_int
from py_ecc.optimized_bls12_381 import multiply, add, Z1

HOST = os.environ.get("TTG_HOST", "127.0.0.1")
PORT = int(os.environ.get("TTG_PORT", "1337"))
s = socket.create_connection((HOST, PORT), timeout=60)
s.settimeout(120)
buf = b""
while b">> " not in buf:
    c = s.recv(65536)
    if not c:
        break
    buf += c
txt = buf.decode(errors="replace")
i = txt.find("{")
depth = 0
j = i
while j < len(txt):
    if txt[j] == "{":
        depth += 1
    elif txt[j] == "}":
        depth -= 1
        if depth == 0:
            break
    j += 1
inst = json.loads(txt[i:j + 1])
json.dump(inst, open("inst_live.json", "w"))
print("instance ok, toll", len(inst["toll"]), flush=True)
srs, C, evals, b = decode_instance(inst)
g1 = srs.g1_pows


def rref(A):
    A = [[Fraction(x) for x in row] for row in A]
    m, n = len(A), len(A[0])
    piv = []
    r = 0
    for c in range(n):
        p = None
        for i in range(r, m):
            if A[i][c] != 0:
                p = i
                break
        if p is None:
            continue
        A[r], A[p] = A[p], A[r]
        pv = A[r][c]
        A[r] = [x / pv for x in A[r]]
        for i in range(m):
            if i != r and A[i][c] != 0:
                f = A[i][c]
                A[i] = [A[i][j] - f * A[r][j] for j in range(n)]
        piv.append(c)
        r += 1
        if r == m:
            break
    return A, piv


B = []
for k in range(32):
    r = [0] * 33
    r[k] = 1
    r[32] = b[k]
    B.append(r)
r = [0] * 33
r[32] = R
B.append(r)
t0 = time.time()
red = lll_int(B)
print("lll", round(time.time() - t0, 1), flush=True)
rows = []
for row in red:
    c = row[:32]
    if not any(c):
        continue
    if sum(ci * bi for ci, bi in zip(c, b)) % R != 0:
        continue
    rows.append((max(abs(v) for v in c), c))
rows.sort(key=lambda z: z[0])
sel_rows = []
for norm, c in rows:
    if len(rref(sel_rows + [c])[1]) > len(sel_rows):
        sel_rows.append(c)
    if len(sel_rows) == 16:
        break
print("rank", len(rref(sel_rows)[1]), flush=True)


def zero_one(Cm):
    m, n = len(Cm), len(Cm[0])
    A, piv = rref(Cm)
    free = [j for j in range(n) if j not in piv]
    out = []
    for bits in itertools.product((0, 1), repeat=len(free)):
        v = [Fraction(0)] * n
        for jj, val in zip(free, bits):
            v[jj] = Fraction(val)
        ok = True
        for ii, p in enumerate(piv):
            val = -sum(A[ii][jj] * v[jj] for jj in free)
            if val not in (0, 1):
                ok = False
                break
            v[p] = val
        if ok:
            out.append([int(x) for x in v])
    return out


vs = [v for v in zero_one(sel_rows) if any(v)]
print("cands", len(vs), flush=True)


def solve_mod(A, bv):
    m, n = len(A), len(A[0])
    M = [[A[i][j] % R for j in range(n)] + [bv[i] % R] for i in range(m)]
    piv = []
    r = 0
    for c in range(n):
        p = None
        for i in range(r, m):
            if M[i][c] % R:
                p = i
                break
        if p is None:
            continue
        M[r], M[p] = M[p], M[r]
        inv = pow(M[r][c], -1, R)
        M[r] = [(x * inv) % R for x in M[r]]
        for i in range(m):
            if i != r and M[i][c] % R:
                f = M[i][c]
                M[i] = [(M[i][j] - f * M[r][j]) % R for j in range(n + 1)]
        piv.append(c)
        r += 1
        if r == m:
            break
    if r < n:
        return None
    sol = [0] * n
    for i, c in enumerate(piv):
        sol[c] = M[i][n]
    if all(sum(A[i][j] * sol[j] for j in range(n)) % R == bv[i] % R for i in range(m)):
        return sol
    return None


qL = normalize(C["qL"])
sel = None
for sub in itertools.combinations(range(len(vs)), 16):
    Xp = [[vs[j][i] for j in sub] for i in range(32)]
    ss = solve_mod(Xp, b)
    if ss is None:
        continue
    cand = sorted(ss)
    if any(x == 0 for x in cand):
        continue
    if normalize(multi_scale1([(g1[i], c) for i, c in enumerate(cand)])) == qL:
        sel = cand
        break
if sel is None:
    print("SEL NOT FOUND")
    sys.exit(1)
print("sel recovered:", hex(sel[0]), flush=True)

ch = kzg.challenges(C, evals, sel, Z1, Z1)
zeta, mu = ch["zeta"], ch["mu"]
zomega = zeta * OMEGA_N % R
Fz, Fw = kzg.targets(C, evals, ch)[:2]
lam = mu * ((zomega - zeta) % R) % R
inv = pow(lam, -1, R)
T = add(Fz, multiply(Fw, mu % R))
Ww = multiply(T, (-inv) % R)
Wz = multiply(Ww, (-mu) % R)
ok = kzg.verify(srs, C, evals, sel, Wz, Ww)
print("local verify:", ok, flush=True)
nx, ny = normalize(Wz)
mx, my = normalize(Ww)
sub = {"selector": [hex(x) for x in sel],
       "W_zeta": [hex(int(nx)), hex(int(ny))],
       "W_zomega": [hex(int(mx)), hex(int(my))]}
line = json.dumps(sub) + "\n"
s.sendall(line.encode())
resp = b""
try:
    while True:
        c = s.recv(65536)
        if not c:
            break
        resp += c
except Exception as e:
    print("recv end", type(e).__name__)
print("SERVER SAYS:", resp.decode(errors="replace").strip(), flush=True)
s.close()