#!/usr/bin/env python3
"""Answer the Fl!t remote quiz (DFIR menu, challenge 3) end to end.

The service wraps every question in a proof-of-work ("find the remainder of
a % b"), which changes on each step. The answers below were derived from the
handout by the other scripts in this folder - the script only drives the quiz
and prints the flag when it finishes.

Usage:
    python3 answer_remote.py <host> <port>
"""
import socket
import sys
import time
import re

# The quiz instance is provided per-session (host/port), so the addresses are
# arguments, not baked in. The answers were derived from the handout by the
# other scripts in this folder - this script only drives the quiz.

ANSWERS = {
    "When was the first time when the logs were first installed?": "2026-12-04 19:54:23",
    "What is the MD5 of the URL using which the .zip file has been downloaded?": "339F72D1185C8A1596E475BDB48C4E60",
    "What is the initial latitude and longitude of the drone when the flight began?": "13.05, 80.28",
    "Determine the UTC timestamp of the drone's final transition?": "2026-12-04 12:44:26.18",
    "How many flight mode transitions occurred throughout the flight?": "13",
    "What is the IP address and the port number?": "192.168.56.110:14550",
}


class Client:
    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), timeout=25)
        self.s.settimeout(2)
        self.buf = ""

    def read_until(self, markers, maxt=35):
        if isinstance(markers, str):
            markers = [markers]
        end = time.time() + maxt
        while time.time() < end:
            try:
                chunk = self.s.recv(4096)
                if not chunk:
                    break
                self.buf += chunk.decode(errors="replace")
            except socket.timeout:
                pass
            if any(m in self.buf for m in markers):
                break
        out, self.buf = self.buf, ""
        return out

    def send(self, line):
        self.s.sendall((line + "\n").encode())


def solve_pow(text):
    m = re.search(r"(\d+)\s*%\s*(\d+)\s*=", text)
    return str(int(m.group(1)) % int(m.group(2))) if m else None


def main():
    host = sys.argv[1] if len(sys.argv) > 1 else "<host>"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    c = Client(host, port)
    c.read_until("Select a challenge")
    c.send("3")
    t = c.read_until("Remainder:")
    while True:
        if "bi0sctf{" in t:
            print("FLAG:", re.findall(r"bi0sctf\{[^}]*\}", t))
            return
        ans = solve_pow(t)
        if ans is None:
            print("no POW:", repr(t[-200:]))
            return
        c.send(ans)
        q = c.read_until("Answer:")
        key = next((k for k in ANSWERS if k in q), None)
        if key is None:
            print("unknown question:\n", q[-700:])
            return
        print(">>>", key, "=>", ANSWERS[key])
        c.send(ANSWERS[key])
        t = c.read_until(["Remainder:", "bi0sctf{", "Wrong", "Invalid"])
        if "Correct" not in t:
            print("stopping (bad answer or exit):", t[:200])
            return


if __name__ == "__main__":
    main()