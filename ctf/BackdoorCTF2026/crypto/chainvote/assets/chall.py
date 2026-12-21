import hashlib
import json
import secrets
from math import gcd
from sympy import nextprime
from chall_secrets import FLAG, getRandom

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

NONCE_BIAS_BITS = 6
CHECKPOINT_LIMIT = 128

def add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    if a == b:
        m = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P

def mul(k, pt):
    acc = None
    while k:
        if k & 1:
            acc = add(acc, pt)
        pt = add(pt, pt)
        k >>= 1
    return acc

def H(*parts):
    data = "|".join(map(str, parts)).encode()
    return int.from_bytes(hashlib.sha256(data).digest(), "big") % N

def genRSA():
    e = 65537
    while True:
        g1, k1 = getRandom()
        assert pow(sum(map(int, str(g1))) + k1, k1) == g1
        g2, k2 = getRandom()
        assert pow(sum(map(int, str(g2))) + k2, k2) == g2
        p, q = nextprime(g1), nextprime(g2)
        phi = (p - 1) * (q - 1)
        if p != q and gcd(e, phi) == 1:
            return p * q, e, pow(e, -1, phi)

class User:
    def __init__(self, sk, name, stake):
        self.vote = [0, 1]
        self.x, self.y = mul(sk, G)
        self.name = name
        self.stake = stake

    def castVote(self, boolean):
        return (self.x * self.vote[boolean], self.y * self.vote[boolean])

    def login(self, k):
        return mul(k % N, G) == (self.x, self.y)

class Chain:
    def __init__(self, d):
        self.d = d
        self.blocks = []

    def submit(self, user, sk, proposal, choice):
        height = len(self.blocks)
        ballot = user.castVote(choice)
        r = H(self.d, user.x, height)
        R = mul(r, G)
        e = H(R, (user.x, user.y), proposal, ballot)
        self.blocks.append({
            "height": height, "voter": user.name, "proposal": proposal,
            "ballot": ballot, "R": R, "s": (r + e * sk) % N,
            "prev": hashlib.sha256(json.dumps(self.blocks[-1:]).encode()).hexdigest(),
        })

class Guardian:
    def __init__(self):
        self._x = secrets.randbelow(N - 1) + 1
        self.pk = mul(self._x, G)

    def checkpoint(self, head):

        k = secrets.randbelow(1 << (256 - NONCE_BIAS_BITS))
        R = mul(k, G)
        e = H("checkpoint", R, self.pk, head)
        return {"head": head, "R": R, "s": (k + e * self._x) % N}

    def verify(self, order, R, s):
        e = H("release", R, self.pk, order)
        return mul(s, G) == add(R, mul(e, self.pk))

def tally(chain, users, proposal):
    counted = {}
    for b in chain.blocks:
        if b["proposal"] != proposal or b["ballot"] == (0, 0):
            continue
        counted.setdefault(b["voter"], True)
    return sum(users[name].stake for name in counted)

def main():
    n, e, d = genRSA()
    chain = Chain(d)
    guardian, signed = Guardian(), 0
    order = secrets.token_hex(16)
    users, keys = {}, {}
    for name, stake in [("alice", 20), ("bob", 20), ("carol", 10), ("you", 0)]:
        keys[name] = secrets.randbelow(N - 1) + 1
        users[name] = User(keys[name], name, stake)
    total_stake = sum(u.stake for u in users.values())

    for name, choice in [("alice", True), ("bob", True), ("carol", False)]:
        chain.submit(users[name], keys[name], 1, choice)

    print("=== ChainVote ===")
    print(f"registrar e = {e}")
    print(f"your private key = {keys['you']}")
    print(f"guardian pk = {guardian.pk}")
    print(f"release order = {order}")
    print(f"total stake = {total_stake}, pass threshold = tally(proposal 2) >= total stake (unanimous)")

    while True:
        cmd = input("[users|ledger|vote|checkpoint|release|quit]> ").strip()
        if cmd == "users":
            print(json.dumps({u.name: {"pk": (u.x, u.y), "stake": u.stake}
                              for u in users.values()}))
        elif cmd == "ledger":
            print(json.dumps(chain.blocks))
        elif cmd == "vote":
            user = users.get(input("name: ").strip())
            if user is None:
                print("no such user")
                continue
            k = int(input("Enter your key: "))
            if not user.login(k):
                print("login failed")
            else:
                choice = input("yes/no: ").strip() == "yes"
                chain.submit(user, k % N, 2, choice)
                print("ballot mined")
        elif cmd == "checkpoint":
            if signed >= CHECKPOINT_LIMIT:
                print("HSM rate limit reached")
                continue
            signed += 1
            head = hashlib.sha256(json.dumps(chain.blocks).encode()).hexdigest()
            print(json.dumps(guardian.checkpoint(head)))
        elif cmd == "release":
            try:
                Rx, Ry, s = (int(input(f"{f}: ")) for f in ("R.x", "R.y", "s"))
                ok = guardian.verify(order, (Rx, Ry), s)
            except (ValueError, TypeError):
                ok = False
            if tally(chain, users, 2) < total_stake:
                print("proposal 2 has not passed")
            else:
                print(FLAG if ok else "guardian signature invalid")
        elif cmd == "quit":
            break

if __name__ == "__main__":
    main()
