import json
import signal
import sys
from hashlib import sha256, shake_256
from secrets import randbits, token_bytes

import dpf
from prng import PRNG, W

FLAG = b"bi0sCTF{redacted}"

N_FLAGGED = 24
N_HIDDEN = 48
ETA = 1024
RHO = 1016
QBITS = 128
ECHO = 40
BUCKET = 32
NONCE = QBITS - 1 - BUCKET

SESSION = 300
Λ = dpf.Λ
D = dpf.D


def build():

    seed = 0
    while not seed:
        seed = randbits(W)

    rng = PRNG([(seed >> i) & 1 for i in reversed(range(W))])

    total = N_FLAGGED + N_HIDDEN
    echoes = [rng.getint(ECHO) for _ in range(N_FLAGGED)]
    slots = [randbits(D) for _ in range(total)]
    msgs = [token_bytes(Λ) for _ in range(total)]
    assert all(len(m) == Λ for m in msgs), "Unforeseen."

    keys = []
    for a, m in zip(slots, msgs):
        root0 = shake_256(rng.getbytes(Λ)).digest(Λ)
        root1 = shake_256(rng.getbytes(Λ)).digest(Λ)
        keys.append(dpf.gen(a, m, root0, root1)[0])

    MOD = randbits(ETA) | (1 << (ETA - 1)) | 1
    assert MOD.bit_length() == ETA and MOD & 1, "Incorrect."

    tokens = []
    for e in echoes:
        q = (1 << (QBITS - 1)) | ((e >> (ECHO - BUCKET)) << NONCE) | randbits(NONCE)
        r = randbits(RHO)

        assert q.bit_length() == QBITS, "Sad."
        assert (q >> NONCE) & ((1 << BUCKET) - 1) == e >> (ECHO - BUCKET), "no Sand..."
        assert r < (1 << RHO), "hmmm..."

        tokens.append(MOD * q + r)

    seal = sha256(b"".join(msgs[N_FLAGGED:])).digest()
    enc = bytes(a ^ b for a, b in zip(FLAG, shake_256(seal).digest(len(FLAG))))
    return keys, tokens, enc


def key_json(k):
    _, cws, f = k
    return {"cws": [[c.hex(), a, b] for c, a, b in cws], "cw_last": f.hex()}


WORD = "paths> "

_ROWS = (
    ("1", "Memory",        "mine.."),
    ("2", "Cmd i",         "command.."),
    ("3", "Strip i",       "protection"),
    ("4", "Vault",         "the sealed contents"),
    ("9", "World",         "show this again"),
    ("0", "Die",           "leave the paths"),
)


def _framed():
    head = "THE CONVERGENCE"
    foot = "- VIOLENCE"
    body = [f"{n}  {cmd:<15}{desc}" for n, cmd, desc in _ROWS]
    w = max(len(t) for t in body + [head, foot]) + 2
    bar = lambda l, r: l + "─" * w + r
    row = lambda t: "│ " + t.ljust(w - 2) + " │"
    return "\n" + "\n".join(
        [bar("┌", "┐"), row(head), bar("├", "┤")]
        + [row(b) for b in body]
        + [bar("├", "┤"), row(foot), bar("└", "┘")]) + "\n"

def reply(obj):
    print(json.dumps(obj), flush=True)

def err(msg):
    reply({"error": msg})

MENU = _framed()
assert WORD not in MENU, "this WORD shall not occur here..."

def serve(keys, tokens, enc):
    total = len(keys)
    print(MENU, flush=True)
    while True:
        print(WORD, end="", flush=True)
        line = sys.stdin.readline()
        if not line:
            return
        parts = line.split()
        if not parts:
            continue
        cmd, args = parts[0].lower(), parts[1:]

        def arg(i, ending, U_speak):
            if i < len(args):
                raw = args[i]
            else:
                print(f"{U_speak} (0..{ending - 1}): ", end="", flush=True)
                nxt = sys.stdin.readline()
                if not nxt:
                    raise EOFError
                raw = nxt.strip()
            if not raw.lstrip("-").isdigit():
                raise ValueError(f"{U_speak}? speak plainly.")
            v = int(raw)
            if not 0 <= v < ending:
                raise ValueError(f"{U_speak} lies beyond 0..{ending - 1}.")
            return v

        try:
            if cmd in ("0", "die", "quit", "exit"):
                print("the paths close.", flush=True)
                return

            elif cmd in ("9", "world", "menu", "help", "?"):
                print(MENU, flush=True)

            elif cmd in ("1", "memory"):
                reply({"voices": total,
                       "flagged": N_FLAGGED,
                       "silenced": N_HIDDEN,
                       "flagged_voices": f"0..{N_FLAGGED - 1}",
                       "silenced_voices": f"{N_FLAGGED}..{total - 1}",
                       "slot_bits": D,
                       "seed_len": Λ,
                       "echo_bits": ECHO,
                       "bucket_bits": BUCKET,
                       "token": {"eta": ETA, "rho": RHO, "qbits": QBITS},
                       "vault": "sealed."})

            elif cmd in ("2", "cmd"):
                i = arg(0, total, "voice")
                reply({"voice": i, "key": key_json(keys[i])})

            elif cmd in ("3", "strip"):
                i = arg(0, N_FLAGGED, "voice")
                reply({"voice": i, "token": hex(tokens[i])})

            elif cmd in ("4", "vault"):
                reply({"SEALED": enc.hex()})

            else:
                err("not of this world.")

        except EOFError:
            return
        except ValueError as e:
            err(str(e))


def main():
    def expired(*_):
        print("\nthe paths dim.", flush=True)
        sys.exit(0)

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(SESSION)
    serve(*build())


main()