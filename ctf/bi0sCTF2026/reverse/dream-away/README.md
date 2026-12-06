# dream away

[Русская версия](README.ru.md) | [Challenge](https://ctf.bi0s.in/challenge/32)

**Event:** bi0sCTF 2026 · **Category:** Reverse Engineering · **Points:** 100 · **Solved:** 6 December 2026

## Challenge

The supplied artifact is DR34M.exe, a 40,960-byte Windows console executable. The challenge describes dreams as illusions.

## Artifact analysis

The outer PE32+ image declares x86-64 and has six sections. Its unusually large resource section contains an RCDATA resource (ID 0x65, RVA 0x70a0, size 27,648 bytes). The resource is itself a PE DLL. Its machine field declares x86-64, but its instructions decode as AArch64. This discrepancy explains why ordinary x86 disassembly is misleading.

| Artifact | SHA-256 |
| --- | --- |
| DR34M.exe | `4e53f2a273b2ee036f75f4e82c0c0b46abbe1ed8d833613a0e4d94721efc2203` |
| Embedded DLL | `65980025c30521423887c0823dd0fda7469599d22dd8b448469893e951d8b675` |

## Solution approach

The wrapper loads the embedded library and resolves two exports, initialize and dispatcher. The DLL implements a small guest program using Windows fibers. The dispatcher decrypts short instruction fragments as execution progresses, making static analysis of the guest program alone insufficient.

The guest checks a 16-byte input through reversible 64-bit arithmetic, XOR and rotations. The original analysis reconstructed this transformation and recovered the accepted NIGHTMARESPELL.

The first configuration produces a convincing but false message: `n1ghtm4r3_sp3ll_st1ll_h0lds_y0u_tight`. The important observation was that the DLL contains another configuration in the padding of its .dr34m section. Both configurations use the guest verification logic, but the second selects the real encrypted output. The recovered spell serves as the XTEA key.

## Verification

The supplied offline solver was rerun against the original artifact. Both SHA-256 hashes matched, and it reproduced the decoy and masked flag:

```text
decoy (A)  : n1ghtm4r3_sp3ll_st1ll_h0lds_y0u_tight
flag  (B)  : bi0sCTF{y0ur...1s_0v3r}
```

The original Unicorn emulator log also records the flag in guest memory after 2,927 dispatcher steps. It reports an unmapped-memory read rather than a clean termination; this is not evidence of a complete successful emulation. The offline solver independently reproduces the output.

## Lessons learned

- Verify instruction architecture independently of executable metadata.
- Inspect resources and section padding, not just ordinary code sections.
- Treat plausible plaintext as a hypothesis until it matches the expected flag format.

The flag is intentionally masked in this public write-up. The original executable and solver are not included in this publication.
