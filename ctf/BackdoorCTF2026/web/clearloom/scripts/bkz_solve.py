#!/usr/bin/env python3
"""Recover the ternary secret from the Clearloom LWE attestation bundle."""
import argparse
import json
import math
import sys
import time

import gmpy2
from gmpy2 import mpfr

from lll_int import lll_int as lll_reduce_full
from lattice_tools import add_row_to_earlier, swap_adjacent

gmpy2.get_context().precision = 128


def build_lattice(bundle):
    A = bundle["A"]
    b = bundle["b"]
    q = bundle["q"]
    n = bundle["n"]
    m = len(b)
    dim = n + m + 1
    rows = []
    for j in range(n):
        row = [0] * dim
        row[j] = 1
        for i in range(m):
            row[n + i] = A[i][j]
        rows.append(row)
    for i in range(m):
        row = [0] * dim
        row[n + i] = q
        rows.append(row)
    row = [0] * dim
    for i in range(m):
        row[n + i] = b[i]
    row[-1] = 1
    rows.append(row)
    return rows


def block_gso(d, lam, K, beta):
    gs = [float(mpfr(d[K + i + 1]) / mpfr(d[K + i])) for i in range(beta)]
    mus = [[0.0] * beta for _ in range(beta)]
    for a in range(1, beta):
        row = lam[K + a]
        ma = mus[a]
        for b in range(a):
            ma[b] = float(mpfr(row[K + b]) / mpfr(d[K + b + 1]))
    return gs, mus


def enum_block(d, lam, K, beta, node_limit=300000, time_limit=1.0, factor=0.999999):
    gs, mus = block_gso(d, lam, K, beta)
    bound2 = gs[0] * factor
    center = [0.0] * beta
    coeff = [0] * beta
    best = [bound2, None]
    nodes = [0]
    t0 = time.time()
    aborted = [False]

    def rec(i, partial):
        nodes[0] += 1
        if nodes[0] > node_limit:
            aborted[0] = True
            return
        if (nodes[0] & 2047) == 0 and time.time() - t0 > time_limit:
            aborted[0] = True
            return
        rem = bound2 - partial
        if rem <= 0:
            return
        gi = gs[i]
        if gi <= 0:
            return
        radius = math.sqrt(rem / gi)
        if i == 0:
            if abs(1.0 + center[0]) <= radius + 1e-12:
                t = 1.0 + center[0]
                newp = partial + t * t * gi
                if newp < best[0]:
                    coeff[0] = 1
                    best[0] = newp
                    best[1] = coeff.copy()
            return
        ctr = -center[i]
        lo = math.ceil(ctr - radius - 1e-12)
        hi = math.floor(ctr + radius + 1e-12)
        if lo > hi:
            return
        start = int(math.floor(ctr + 0.5))
        if start < lo:
            start = lo
        elif start > hi:
            start = hi
        if hi - lo <= 64:
            cands = list(range(lo, hi + 1))
            cands.sort(key=lambda c: abs(c - ctr))
        else:
            cands = [start]
            delta = 1
            while True:
                a = start - delta
                b = start + delta
                added = False
                if a >= lo:
                    cands.append(a)
                    added = True
                if b <= hi:
                    cands.append(b)
                    added = True
                if not added:
                    break
                delta += 1
        row = mus[i]
        for c in cands:
            t = c + center[i]
            newp = partial + t * t * gi
            if newp >= best[0]:
                continue
            coeff[i] = c
            for l in range(i):
                center[l] += c * row[l]
            rec(i - 1, newp)
            for l in range(i):
                center[l] -= c * row[l]
            if aborted[0]:
                return

    rec(beta - 1, 0.0)
    return best[0], best[1], nodes[0], aborted[0]


def lll_reduce_range(B, d, lam, k_start, k_end, delta_num=3, delta_den=4, max_iter=2000000):
    n = len(B)
    k_end = min(n, k_end)
    k = max(int(k_start), 1)
    it = 0
    swaps = 0
    while k < k_end:
        it += 1
        if it > max_iter:
            break
        for j in range(k - 1, -1, -1):
            v = lam[k][j]
            den = d[j + 1]
            if 2 * abs(v) > den:
                r = (2 * v + den) // (2 * den)
                if r != 0:
                    r = int(r)
                    bk = B[k]
                    bj = B[j]
                    B[k] = [a - r * b for a, b in zip(bk, bj)]
                    lamk = lam[k]
                    lamj = lam[j]
                    for l in range(j):
                        lamk[l] = lamk[l] - r * lamj[l]
                    lamk[j] = lamk[j] - r * den
        L = lam[k][k - 1]
        if delta_den * d[k + 1] * d[k - 1] >= delta_num * d[k] * d[k] - delta_den * L * L:
            k += 1
        else:
            swap_adjacent(B, d, lam, k)
            swaps += 1
            k = max(k - 1, 1)
    return it, swaps


def check_target(B, bundle):
    n = bundle["n"]
    m = bundle["m"]
    q = bundle["q"]
    A = bundle["A"]
    b = bundle["b"]
    eb = bundle["e_bound"]
    for idx, row in enumerate(B):
        last = row[-1]
        if abs(last) != 1:
            continue
        secret = [-last * x for x in row[:n]]
        if not all(x in (-1, 0, 1) for x in secret):
            continue
        errs = []
        maxe = 0
        for i in range(m):
            val = (b[i] - sum(A[i][j] * secret[j] for j in range(n))) % q
            if val > q // 2:
                val -= q
            errs.append(val)
            maxe = max(maxe, abs(val))
        if maxe <= eb:
            return idx, secret, maxe, errs
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", default="bundle.json")
    parser.add_argument("--out", default="sol.json")
    parser.add_argument("--beta", type=int, default=20)
    parser.add_argument("--max-tours", type=int, default=50)
    parser.add_argument("--node-limit", type=int, default=300000)
    parser.add_argument("--time-limit", type=float, default=1.0)
    args = parser.parse_args()

    bundle = json.load(open(args.bundle, encoding="utf-8"))
    B = build_lattice(bundle)
    n = len(B)
    print("built lattice dimension", n, "beta", args.beta, flush=True)

    t0 = time.time()
    B, d, lam = lll_reduce_full(B, delta_num=3, delta_den=4, verbose=True)
    print("initial exact LLL finished in", round(time.time() - t0, 2), "s", flush=True)

    for tour in range(args.max_tours):
        t_tour = time.time()
        changes = 0
        K = 0
        while K < n:
            be = min(args.beta, n - K)
            if be < 2:
                K += 1
                continue
            bestp, coeff, nodes, aborted = enum_block(
                d, lam, K, be, node_limit=args.node_limit, time_limit=args.time_limit
            )
            if aborted:
                K += 1
                continue
            if coeff is not None:
                for i in range(1, be):
                    if coeff[i]:
                        add_row_to_earlier(B, d, lam, K, K + i, coeff[i])
                lll_reduce_range(
                    B, d, lam, max(K, 1), min(n, K + be + 2), delta_num=99, delta_den=100
                )
                changes += 1
                res = check_target(B, bundle)
                if res is not None:
                    idx, secret, maxe, errs = res
                    print("target found tour", tour, "K", K, "row", idx, "maxe", maxe, flush=True)
                    json.dump({"s": secret, "e": errs}, open(args.out, "w", encoding="utf-8"))
                    return
                K += 1
            else:
                K += 1

        lll_reduce_range(B, d, lam, 1, n, delta_num=3, delta_den=4)
        res = check_target(B, bundle)
        if res is not None:
            idx, secret, maxe, errs = res
            print("target found at tour end", tour, "row", idx, "maxe", maxe, flush=True)
            json.dump({"s": secret, "e": errs}, open(args.out, "w", encoding="utf-8"))
            return
        print("tour", tour, "changes", changes, "time", round(time.time() - t_tour, 2), flush=True)
        if changes == 0:
            break
    raise SystemExit("target not found")


if __name__ == "__main__":
    main()
