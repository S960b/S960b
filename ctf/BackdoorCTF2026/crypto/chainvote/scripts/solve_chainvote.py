#!/usr/bin/env python3
import argparse
import hashlib
import json
import math
import os
import random
import socket
import sys
import time
from math import gcd

from sympy import nextprime
from fpylll import IntegerMatrix, LLL

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)
E_RSA = 65537
NONCE_BITS = 250
CHECKPOINTS = 128


def inv(a, m):
    return pow(a, -1, m)


def add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    if a == b:
        m = 3 * a[0] * a[0] * inv(2 * a[1], P) % P
    else:
        m = (b[1] - a[1]) * inv(b[0] - a[0], P) % P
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


class Conn:
    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), timeout=60)
        self.s.settimeout(60)
        self.f = self.s.makefile("rwb")

    def recv_until(self, marker):
        buf = b""
        while not buf.endswith(marker):
            ch = self.f.read(1)
            if not ch:
                raise EOFError("connection closed while waiting for %r" % marker)
            buf += ch
        return buf.decode(errors="replace")

    def sendline(self, value):
        self.f.write((value if isinstance(value, str) else str(value)).encode() + b"\n")
        self.f.flush()

    def prompt(self):
        return self.recv_until(b"]> ")


def get_json(conn, command):
    conn.sendline(command)
    out = conn.prompt()
    for line in out.splitlines():
        line = line.strip()
        if (line.startswith("{") and line.endswith("}")) or (
            line.startswith("[") and line.endswith("]")
        ):
            return json.loads(line)
    raise RuntimeError("no JSON in response: %r" % out)


def do_vote(conn, name, sk, yes=True):
    conn.sendline("vote")
    conn.recv_until(b"name: ")
    conn.sendline(name)
    conn.recv_until(b"Enter your key: ")
    conn.sendline(str(sk))
    conn.recv_until(b"yes/no: ")
    conn.sendline("yes" if yes else "no")
    out = conn.prompt()
    if "ballot mined" not in out:
        raise RuntimeError("vote failed: %r" % out)


def enum_solutions(kmin, kmax):
    out = []
    for k in range(kmin, kmax + 1):
        upper = int(k * (15 + 10 * math.log10(max(10, k)))) + 100
        for x in range(k, upper):
            g = x ** k
            if sum(map(int, str(g))) == x - k:
                out.append((k, x, g))
    return out


def recover_registrar_d(x_you, height_you, r_you):
    sols = []
    primes = []
    k_limit = 128
    started = time.time()
    while k_limit <= 512:
        kmin = sols[-1][0] + 1 if sols else 2
        new_sols = enum_solutions(kmin, k_limit)
        sols.extend(new_sols)
        print(
            "enumerated up to %d: new %d, total %d, %.1fs"
            % (k_limit, len(new_sols), len(sols), time.time() - started),
            flush=True,
        )

        new_start = len(primes)
        for idx in range(new_start, len(sols)):
            primes.append(nextprime(sols[idx][2]))
        print(
            "nextprime computed for %d candidates, %.1fs"
            % (len(primes), time.time() - started),
            flush=True,
        )

        for i, p in enumerate(primes):
            jstart = new_start if i < new_start else 0
            for j in range(jstart, len(primes)):
                if i == j:
                    continue
                q = primes[j]
                if p == q:
                    continue
                phi = (p - 1) * (q - 1)
                if gcd(E_RSA, phi) != 1:
                    continue
                d = pow(E_RSA, -1, phi)
                if H(d, x_you, height_you) == r_you:
                    print(
                        "d found from k/x pairs %s and %s, %.1fs"
                        % (sols[i][:2], sols[j][:2], time.time() - started),
                        flush=True,
                    )
                    return d
        k_limit += 64
    raise RuntimeError("d not found up to k limit")


def recover_guardian_key(sigs, gpk):
    m = len(sigs)
    bound = 1 << (NONCE_BITS - 1)
    scale = 64
    embed = 1 << 258
    dim = m + 2
    matrix = IntegerMatrix(dim, dim)
    for i in range(m):
        matrix[i, i] = scale * N
        matrix[m, i] = -scale * sigs[i][0]
        matrix[m + 1, i] = scale * ((sigs[i][1] - bound) % N)
    matrix[m, m] = 1
    matrix[m + 1, m + 1] = embed

    started = time.time()
    LLL.reduction(matrix, delta=0.999)
    print("LLL finished in %.1fs" % (time.time() - started), flush=True)

    for row_idx in range(dim):
        row = [matrix[row_idx, col] for col in range(dim)]
        if abs(row[m + 1]) == embed:
            candidate = (row[m] if row[m + 1] == embed else -row[m]) % N
            if mul(candidate, G) == gpk:
                return candidate
    raise RuntimeError("guardian key not recovered")


def main():
    parser = argparse.ArgumentParser(description="ChainVote solver")
    parser.add_argument(
        "host",
        nargs="?",
        default=os.environ.get("CHAINVOTE_HOST", "<host>"),
        help="challenge host",
    )
    parser.add_argument("port", nargs="?", type=int, default=6003, help="challenge port")
    args = parser.parse_args()
    if not args.host or args.host == "<host>":
        print("usage: solve_chainvote.py <host> [port]", file=sys.stderr)
        return 2

    conn = Conn(args.host, args.port)
    banner = conn.prompt()
    print(banner, flush=True)

    lines = banner.splitlines()
    sk_you = int([line for line in lines if "your private key" in line][0].split("=")[1])
    gpk = eval([line for line in lines if "guardian pk" in line][0].split("=", 1)[1])
    order = [line for line in lines if "release order" in line][0].split("=")[1].strip()
    users = get_json(conn, "users")
    if tuple(users["you"]["pk"]) != mul(sk_you, G):
        raise RuntimeError("printed private key does not match users output")

    do_vote(conn, "you", sk_you, True)
    ledger = get_json(conn, "ledger")
    own_block = ledger[-1]
    if own_block["voter"] != "you" or own_block["height"] != 3:
        raise RuntimeError("unexpected own block")
    x_you, y_you = users["you"]["pk"]
    e_you = H(tuple(own_block["R"]), (x_you, y_you), own_block["proposal"], tuple(own_block["ballot"]))
    r_you = (own_block["s"] - e_you * sk_you) % N
    print("learned H(d, x_you, 3) from own ballot", flush=True)

    d = recover_registrar_d(x_you, own_block["height"], r_you)

    keys = {"you": sk_you}
    for block in ledger:
        voter = block["voter"]
        if voter in keys:
            continue
        x, y = users[voter]["pk"]
        r = H(d, x, block["height"])
        e = H(tuple(block["R"]), (x, y), block["proposal"], tuple(block["ballot"]))
        sk = (block["s"] - r) * pow(e, -1, N) % N
        if mul(sk, G) != (x, y):
            raise RuntimeError("key check failed for %s" % voter)
        keys[voter] = sk
        print("recovered private key for %s" % voter, flush=True)

    for voter in ("alice", "bob", "carol"):
        do_vote(conn, voter, keys[voter], True)
        print("cast yes vote as %s" % voter, flush=True)

    ledger = get_json(conn, "ledger")
    counted = set()
    for block in ledger:
        if block["proposal"] == 2 and tuple(block["ballot"]) != (0, 0):
            counted.add(block["voter"])
    tally = sum(users[name]["stake"] for name in counted)
    print("proposal 2 tally: %d" % tally, flush=True)
    if tally < 50:
        raise RuntimeError("tally is still short")

    started = time.time()
    sigs = []
    for _ in range(CHECKPOINTS):
        conn.sendline("checkpoint")
        out = conn.prompt()
        cp = None
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                cp = json.loads(line)
                break
        if cp is None:
            raise RuntimeError("checkpoint parse failed")
        R = tuple(cp["R"])
        e = H("checkpoint", R, gpk, cp["head"])
        sigs.append((e, cp["s"]))
    print("collected %d biased checkpoints in %.1fs" % (len(sigs), time.time() - started), flush=True)

    gx = recover_guardian_key(sigs, gpk)
    print("recovered guardian private key", flush=True)

    k = random.randrange(1, N)
    R = mul(k, G)
    e = H("release", R, gpk, order)
    s = (k + e * gx) % N
    conn.sendline("release")
    conn.recv_until(b"R.x: ")
    conn.sendline(str(R[0]))
    conn.recv_until(b"R.y: ")
    conn.sendline(str(R[1]))
    conn.recv_until(b"s: ")
    conn.sendline(str(s))
    response = conn.prompt()
    print(response, flush=True)
    conn.sendline("quit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
