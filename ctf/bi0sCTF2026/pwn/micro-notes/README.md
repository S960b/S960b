# Micro Notes (Pwn)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/17)

**bi0sCTF 2026 | Pwn | 100 points | Solved**

The service exposes a menu-driven note application. At process start it reads `flag.txt` into a global variable, and later the `Sync` operation copies it into a heap allocation. The `notes` array has 20 entries.

**Vulnerability:** a use-after-free caused by wraparound of a 4-bit allocator tag. The custom allocator embeds the tag in the high four pointer bits and increments it modulo 16 on `free`. After 16 allocation/free cycles on the same chunk, a stale pointer becomes valid again.

**Exploit:** For slots 0–15, allocate and immediately delete a note. Call `Sync` to place the flag on the reused chunk, then `Read Note 0`; the stale pointer passes `tagcheck` after the tag wraps to zero. The server prints the flag followed by zero-padding.

```text
bi0sctf{ZMetJ8TIVMvF2E/tTn/LQA==}
```

The flag was accepted by the platform (`isAccepted: true`, 100 points).

Files: `assets/chall` (21,728-byte x86-64 ELF), `assets/Dockerfile`, `assets/entrypoint.sh`, `scripts/exploit.py` (the original working remote exploit), and `FLAG_micro_notes.txt`. Details and the local test: [solve.md](solve.md).
