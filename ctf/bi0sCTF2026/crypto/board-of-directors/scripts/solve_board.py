#!/usr/bin/env python3
import argparse
import itertools
import json
import math
import re
import select
import secrets
import socket
import sys
import time
from fractions import Fraction
from hashlib import sha256

from sympy import Matrix, Rational
from sympy.matrices.normalforms import hermite_normal_form
from fastecdsa.curve import P256
from fastecdsa.point import Point

N = 10
T = 5
AD = b"CEO position change request"
B = 1 << (8 * 23)
Q = P256.q
G = P256.G
FLAG_RE = re.compile(rb"bi0sCTF\{[a-zA-Z0-9_]+\}")


def gs(basis):
    n = len(basis)
    width = len(basis[0])
    orthogonal = []
    mu = [[Fraction(0) for _ in range(n)] for _ in range(n)]
    norms = []

    for i, row in enumerate(basis):
        vec = [Fraction(x) for x in row]
        for j in range(i):
            mu[i][j] = sum(Fraction(row[k]) * orthogonal[j][k]
                           for k in range(width)) / norms[j]
            vec = [vec[k] - mu[i][j] * orthogonal[j][k]
                   for k in range(width)]
        orthogonal.append(vec)
        norms.append(sum(x * x for x in vec))

    return mu, norms, orthogonal


def babai_nearest_vector(basis, target):
    mu, norms, orthogonal = gs(basis)
    residual = [Fraction(x) for x in target]
    coeffs = [0] * len(basis)

    for i in range(len(basis) - 1, -1, -1):
        projection = sum(residual[k] * orthogonal[i][k]
                         for k in range(len(target))) / norms[i]
        rounded = math.floor(projection + Fraction(1, 2))
        coeffs[i] = rounded
        residual = [residual[k] - rounded * basis[i][k]
                    for k in range(len(target))]

    return [sum(coeffs[i] * basis[i][j] for i in range(len(basis)))
            for j in range(len(target))]


def recover_small_nonce(samples):
    """Recover x from y_i = e_i*x + k_i mod q, with 0 <= k_i < 2^184."""
    usable = [(int(e) % Q, int(y) % Q) for e, y in samples if int(e) % Q]
    if len(usable) < 4:
        return None

    for group in itertools.combinations(usable, 4):
        m = 4
        generators = [
            [Q if i == j else 0 for j in range(m)]
            for i in range(m)
        ]
        generators.append([e for e, _ in group])

        row_basis = hermite_normal_form(Matrix(generators).T).T
        reduced = row_basis.lll(delta=Rational(3, 4))
        basis = [[int(value) for value in row]
                 for row in reduced.tolist()]
        target = [y for _, y in group]
        close = babai_nearest_vector(basis, target)

        for i, (e, _) in enumerate(group):
            candidate = (close[i] * pow(e, -1, Q)) % Q
            if all((y - e * candidate) % Q < B for e, y in usable):
                return candidate

    return None


class LineSocket:
    def __init__(self, sock):
        self.sock = sock
        self.buffer = b""

    def send_json(self, obj):
        self.sock.sendall(json.dumps(obj, separators=(",", ":")).encode() + b"\n")

    def readline(self, timeout):
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            ready, _, _ = select.select([self.sock], [], [], remaining)
            if not ready:
                raise TimeoutError
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("server closed the connection")
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        return line.decode(errors="replace")


def is_marker_share(vote):
    share = vote.get("share", {})
    return (
        vote.get("i") == 0
        and share.get("Wi") == [G.x, G.y]
        and share.get("ei") == 0
        and share.get("xi_pprime") == 0
        and share.get("zi_pprime") == 0
    )


def recover_party_secrets(observations):
    secrets_by_id = {}
    for party_id, rows in observations.items():
        if len(rows) < 4:
            continue

        x_samples = [(row["ei"], row["xi_pprime"]) for row in rows]
        z_samples = [(row["ei"], row["zi_pprime"]) for row in rows]
        xi = recover_small_nonce(x_samples)
        zi = recover_small_nonce(z_samples)
        if xi is None or zi is None:
            continue

        if not all((row["xi_pprime"] - row["ei"] * xi) % Q < B
                   and (row["zi_pprime"] - row["ei"] * zi) % Q < B
                   for row in rows):
            continue

        secrets_by_id[party_id] = (xi, zi)
        print(f"[+] Recovered share for party {party_id}: {len(rows)} samples")

    return secrets_by_id


def point_from_share(vote):
    x, y = vote["share"]["Wi"]
    return Point(int(x), int(y), curve=P256)


def recover_context_points(last_votes, recovered):
    available = [vote for vote in last_votes
                 if not is_marker_share(vote)
                 and vote["i"] in recovered]

    for first, second in itertools.combinations(available, 2):
        i = first["i"]
        j = second["i"]
        xi, zi = recovered[i]
        xj, zj = recovered[j]
        determinant = (xi * zj - xj * zi) % Q
        if determinant == 0:
            continue

        wi = point_from_share(first)
        wj = point_from_share(second)
        inv_det = pow(determinant, -1, Q)

        R = (zj * wi - zi * wj) * inv_det
        S = (-xj * wi + xi * wj) * inv_det

        for vote in available:
            party_id = vote["i"]
            x, z = recovered[party_id]
            if x * R + z * S != point_from_share(vote):
                break
        else:
            print(f"[+] Recovered final-context points using parties {i} and {j}")
            return R, S

    return None


def make_decryption_share(party_id, xi, zi, R, S):
    Xi = xi * G
    Zi = zi * G
    Wi = xi * R + zi * S

    xi_prime = secrets.randbelow(Q)
    zi_prime = secrets.randbelow(Q)
    Xi_prime = xi_prime * G
    Zi_prime = zi_prime * G
    Wi_prime = xi_prime * R + zi_prime * S

    ei = int.from_bytes(
        sha256(str((S, Xi, Zi, Wi, Xi_prime, Zi_prime, Wi_prime)).encode()).digest(),
        "big",
    ) % Q

    return {
        "i": party_id,
        "share": {
            "Wi": [int(Wi.x), int(Wi.y)],
            "ei": ei,
            "xi_pprime": (xi_prime + ei * xi) % Q,
            "zi_pprime": (zi_prime + ei * zi) % Q,
        },
    }


def run_attempt(host, port, attempt, timeout):
    print(f"[*] Attempt {attempt}: connecting")
    sock = socket.create_connection((host, port), timeout=timeout)
    sock.setblocking(True)
    conn = LineSocket(sock)
    observations = {i: [] for i in range(N)}
    last_votes = None

    try:
        conn.send_json({"option": "register", "name": "BoardCandidate"})
        registration = json.loads(conn.readline(timeout))
        if registration.get("registered") != "BoardCandidate":
            raise RuntimeError(f"registration failed: {registration}")

        marker = {
            "i": 0,
            "share": {
                "Wi": [int(G.x), int(G.y)],
                "ei": 0,
                "xi_pprime": 0,
                "zi_pprime": 0,
            },
        }

        for round_no in range(1, 11):
            conn.send_json({"option": "request_board_appeal"})
            try:
                line = conn.readline(timeout=3.0)
            except TimeoutError:
                # The service is waiting for the registered malicious client.
                conn.send_json(marker)
                line = conn.readline(timeout)

            result = json.loads(line)
            if "votes" not in result:
                raise RuntimeError(f"appeal {round_no} failed: {result}")

            last_votes = result["votes"]
            for vote in last_votes:
                if is_marker_share(vote):
                    continue
                party_id = int(vote["i"])
                share = vote["share"]
                observations[party_id].append({
                    "ei": int(share["ei"]),
                    "xi_pprime": int(share["xi_pprime"]),
                    "zi_pprime": int(share["zi_pprime"]),
                    "Wi": share["Wi"],
                })

            honest_count = sum(not is_marker_share(v) for v in last_votes)
            print(f"[*] Appeal {round_no}/10: collected {honest_count} honest shares")

        recovered = recover_party_secrets(observations)
        if len(recovered) < T:
            print(f"[-] Only {len(recovered)} party shares recovered; retrying")
            return None

        context_points = recover_context_points(last_votes, recovered)
        if context_points is None:
            print("[-] Fewer than two recoverable parties in the last context; retrying")
            return None

        R, S = context_points
        chosen_ids = sorted(recovered)[:T]
        forged = [make_decryption_share(i, *recovered[i], R, S)
                  for i in chosen_ids]

        conn.send_json({
            "option": "unanimous_approval",
            "decryption_shares": forged,
        })
        response = conn.readline(timeout)
        print(f"[+] Server response: {response}")

        match = FLAG_RE.search(response.encode())
        if match:
            return match.group(0).decode()

        try:
            parsed = json.loads(response)
            print(f"[-] Approval did not reveal the token: {parsed}")
        except Exception:
            pass
        return None
    finally:
        sock.close()


def main():
    parser = argparse.ArgumentParser(description="Board of Directors challenge solver")
    parser.add_argument("host")
    parser.add_argument("port", type=int)
    parser.add_argument("--attempts", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()

    for attempt in range(1, args.attempts + 1):
        try:
            flag = run_attempt(args.host, args.port, attempt, args.timeout)
        except (OSError, EOFError, TimeoutError, ValueError, RuntimeError) as exc:
            print(f"[-] Attempt {attempt} failed: {exc}")
            flag = None

        if flag:
            print(f"\n[+] FLAG: {flag}")
            try:
                import subprocess
                subprocess.run(
                    ["xclip", "-selection", "clipboard"],
                    input=flag.encode(),
                    check=False,
                )
                print("[+] Flag copied to clipboard when xclip is available")
            except Exception:
                pass
            return

    print("[-] No flag obtained. Increase --attempts or check the remote endpoint.")
    sys.exit(1)


if __name__ == "__main__":
    main()
