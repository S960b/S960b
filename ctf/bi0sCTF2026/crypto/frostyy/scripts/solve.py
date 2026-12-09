#!/usr/bin/env python3
import argparse
import ast
import json
import re
import socket
import sys

P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3BE39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA051015728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864D87602733EC86A64521F2B18177B200CBBE117577A615D6C770988C0BAD946E208E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF",
    16,
)
Q = (P - 1) // 2
G = 2
ELEMENT_BYTES = (P.bit_length() + 7) // 8
SCALAR_BYTES = (Q.bit_length() + 7) // 8


class Tube:
    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def recv_until(self, marker):
        while marker not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError(f"Connection closed before {marker!r}")
            self.buf += chunk
        pos = self.buf.index(marker)
        out = self.buf[:pos]
        self.buf = self.buf[pos + len(marker):]
        return out

    def sendline(self, value):
        if isinstance(value, str):
            value = value.encode()
        self.sock.sendall(value + b"\n")


def lagrange(party, signers):
    numerator = 1
    denominator = 1
    for other in signers:
        if other != party:
            numerator = numerator * other % Q
            denominator = denominator * (other - party) % Q
    return numerator * pow(denominator, -1, Q) % Q


def hash_to_scalar(domain, *parts):
    import hashlib
    data = domain + b"".join(len(part).to_bytes(8, "big") + part for part in parts)
    wide = hashlib.shake_256(data).digest(2 * SCALAR_BYTES)
    return int.from_bytes(wide, "big") % Q


def parse_hex_pair(block, label):
    match = re.search(rb"Token:\s*\[\s*[\'\"]?(0x[0-9a-fA-F]+)[\'\"]?\s*,\s*[\'\"]?(0x[0-9a-fA-F]+)[\'\"]?\s*\]", block)
    if not match:
        raise ValueError(f"Could not parse {label} token from:\n{block.decode(errors='replace')}")
    return int(match.group(1), 16), int(match.group(2), 16)


def main():
    parser = argparse.ArgumentParser(description="Forge a FROST2 signature for the frostyy challenge")
    parser.add_argument("host")
    parser.add_argument("port", type=int)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    with socket.create_connection((args.host, args.port), timeout=args.timeout) as sock:
        sock.settimeout(args.timeout)
        io = Tube(sock)

        banner = io.recv_until(b"> ")
        print("[+] Connected and parsed challenge banner")

        pub_match = re.search(rb"Public key:\s*(0x[0-9a-fA-F]+)", banner)
        msg_match = re.search(rb"Message:\s*([0-9a-fA-F]+)", banner)
        honest_match = re.search(rb"Honest parties:\s*(\[[^\]]+\])", banner)
        corrupt_match = re.search(rb"Compromised parties:\s*(\[[^\]]+\])", banner)
        shares = {
            int(pid): int(value, 16)
            for pid, value in re.findall(rb"x_(\d+)\s*=\s*(0x[0-9a-fA-F]+)", banner)
        }
        if not all((pub_match, msg_match, honest_match, corrupt_match)):
            raise ValueError("Could not parse the challenge banner")

        public_key = int(pub_match.group(1), 16)
        message = bytes.fromhex(msg_match.group(1).decode())
        honest = ast.literal_eval(honest_match.group(1).decode())
        corrupt = sorted(ast.literal_eval(corrupt_match.group(1).decode()))
        h0, h1 = honest
        c0, c1 = corrupt

        if c0 not in shares or c1 not in shares:
            raise ValueError("The two compromised shares were not found in the banner")

        original_set = tuple(sorted((h0, h1, c0)))
        forged_set = tuple(sorted((h0, c0, c1)))
        ratio = lagrange(h0, forged_set) * pow(lagrange(h0, original_set), -1, Q) % Q

        print(f"\n[+] Honest parties: {h0}, {h1}")
        print(f"[+] Compromised parties: {c0}, {c1}")
        print(f"[+] Original signer set: {original_set}")
        print(f"[+] Forged signer set:   {forged_set}")
        print("[+] Computed Lagrange scaling factor")

        tokens = {}
        for party in (h0, h1):
            io.sendline("1")
            io.recv_until(b"Honest party ID: ")
            io.sendline(str(party))
            response = io.recv_until(b"> ")
            tokens[party] = parse_hex_pair(response, f"party {party}")
            print(f"[+] Received PPO token for party {party}")

        r0, s0 = tokens[h0]
        r1, s1 = tokens[h1]
        tokens[c0] = (
            pow(r0, ratio - 1, P) * pow(r1, -1, P) % P,
            pow(s0, ratio - 1, P) * pow(s1, -1, P) % P,
        )

        request = {
            str(party): [hex(pair[0]), hex(pair[1])]
            for party, pair in tokens.items()
        }
        io.sendline("2")
        io.recv_until(b"JSON: ")
        io.sendline(json.dumps(request, separators=(",", ":")))
        partial = io.recv_until(b"> ")
        print("[+] Received honest partial signature")

        partial_match = re.search(
            rb"Partial signature:\s*R=(0x[0-9a-fA-F]+),\s*z=(0x[0-9a-fA-F]+)",
            partial,
        )
        if not partial_match:
            raise ValueError("The honest signer did not return a partial signature")
        R = int(partial_match.group(1), 16)
        z_h0 = int(partial_match.group(2), 16)

        challenge = hash_to_scalar(
            b"FROST2-H2-v1",
            public_key.to_bytes(ELEMENT_BYTES, "big"),
            message,
            R.to_bytes(ELEMENT_BYTES, "big"),
        )
        z = (
            ratio * z_h0
            + challenge * lagrange(c0, forged_set) * shares[c0]
            + challenge * lagrange(c1, forged_set) * shares[c1]
        ) % Q

        if pow(G, z, P) != R * pow(public_key, challenge, P) % P:
            raise ValueError("Local verification failed; refusing to submit")
        print("\n[+] Forged signature passed local verification")

        io.sendline("3")
        io.recv_until(b"R (hex): ")
        io.sendline(hex(R))
        io.recv_until(b"z (hex): ")
        io.sendline(hex(z))

        output = bytearray()
        while True:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                output.extend(chunk)
            except socket.timeout:
                break
        result = output.decode(errors="replace")
        print(result, end="" if result.endswith("\n") else "\n")

        flag_match = re.search(r"bi0sCTF\{[a-zA-Z0-9_]+\}", result)
        if flag_match:
            print(f"\n[+] FLAG: {flag_match.group(0)}")
        elif "Valid signature" in result:
            print("\n[!] Signature accepted, but no flag text was received.")
        else:
            print("\n[!] No flag detected in the server response.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[!] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
