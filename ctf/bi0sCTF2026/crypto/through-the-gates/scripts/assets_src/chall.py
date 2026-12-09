import json, sys
from secrets import randbelow
from kzg import (R, SRS, VERIF_COMMS, PROOF_COMMS, EVAL_NAMES, SEL_LEN, TOLL_LEN,
BadP, dec_g1_strict, decode_instance, enc_g1, g1mul, verify)

D = 15
FLAG = "bi0sCTF{REDACTED}"
MAXLINE = 8192

BANNER = ('Shoot the two opening proofs.  both gates, or neither:\n'
          '  {"selector": ["0x..", ...],\n'
          '   "W_zeta": ["0x..","0x.."], "W_zomega": ["0x..","0x.."]}\n'
          'if your heart is wavering, do not shoot.')
PROMPT = ">> "


def poly_eval(coeffs, x):
    acc = 0
    for c in reversed(coeffs):
        acc = (acc * x + c) % R
    return acc

def passable(X):
    rows = [sum(v << i for i, v in enumerate(r)) for r in X]
    piv = 0
    for bit in range(SEL_LEN):
        for i in range(piv, len(rows)):
            if rows[i] >> bit & 1:
                rows[piv], rows[i] = rows[i], rows[piv]
                for j in range(len(rows)):
                    if j != piv and rows[j] >> bit & 1:
                        rows[j] ^= rows[piv]
                piv += 1
                break
    return piv == SEL_LEN

def toll(sel):
    while True:
        X = [[randbelow(2) for _ in range(SEL_LEN)] for _ in range(TOLL_LEN)]
        if not passable(X):
            continue
        b = [sum(a * x for a, x in zip(sel, row)) % R for row in X]
        if all(b):
            return b


def gen():
    tau = randbelow(R - 1) + 1
    srs = SRS.setup(3 * D + 8, tau)
    sel = sorted(randbelow(R - 1) + 1 for _ in range(SEL_LEN))
    names = VERIF_COMMS + PROOF_COMMS

    polys = {n: [randbelow(R) for _ in range(D + 1)] for n in names}
    polys["qL"] = sel
    C = {n: g1mul(poly_eval(polys[n], tau)) for n in names}
    evals = {n: randbelow(R) for n in EVAL_NAMES}

    return {
        "srs": srs.encode(),
        "vk": {n: enc_g1(C[n]) for n in VERIF_COMMS},
        "proof": {n: enc_g1(C[n]) for n in PROOF_COMMS},
        "evals": {n: hex(evals[n]) for n in EVAL_NAMES},
        "toll": [hex(x) for x in toll(sel)],
    }


def read_submission():
    line = sys.stdin.readline(MAXLINE + 1)
    if not line:
        raise BadP("None given")
    if len(line) > MAXLINE:
        raise BadP(":/")
    try:
        sub = json.loads(line)
    except json.JSONDecodeError:
        raise BadP("Not valid JSON")
    if not isinstance(sub, dict):
        raise BadP("Must be a JSON object")
    missing = {"selector", "W_zeta", "W_zomega"} - set(sub)
    if missing:
        raise BadP("missing " + ", ".join(sorted(missing)))
    sel = sub["selector"]
    if not isinstance(sel, (list, tuple)) or len(sel) != SEL_LEN:
        raise BadP(f"Selector must be {SEL_LEN} hex strs")
    try:
        vals = [int(str(x), 16) for x in sel]
    except (TypeError, ValueError):
        raise BadP("Selector entries must be hex")

    return vals, dec_g1_strict(sub["W_zeta"]), dec_g1_strict(sub["W_zomega"])


def main():
    instance = gen()
    srs, C, evals, b = decode_instance(instance)
    print(json.dumps(instance), flush=True)
    print(BANNER, flush=True)
    print(PROMPT, end="", flush=True)
    try:
        sel, W_zeta, W_zomega = read_submission()
    except BadP as e:
        print(f"rejected: {e}", flush=True)
        return 1
    works, stage, mirror_id = verify(srs, C, evals, sel, W_zeta, W_zomega)
    if works:
        print(f"{stage} {mirror_id} verified.", FLAG, flush=True)
        return 0
    print(f"{stage} {mirror_id} rejected.", flush=True)
    return 1


sys.exit(main())
