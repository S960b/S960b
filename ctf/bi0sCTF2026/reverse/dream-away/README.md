# Dream Away (reverse)

[Русская версия](README.ru.md) | [Challenge](https://ctf.bi0s.in/challenge/32)

**bi0sCTF 2026 | Reverse Engineering | 100 points | Solved 6 December 2026**

A Windows reverse engineering challenge. Given: one file `DR34M.exe` of 40 960 bytes and a task text
that says "Welcome Sunless, to the nightmare...". Nothing else.

About the input file:

- It is a PE32+ executable for x86-64 with six sections, of which `.rsrc` is 28 KB. The resource
  directory contains one RCDATA entry of 27 648 bytes, and that entry is another PE file: a DLL
  whose PE header claims Machine `0x8664` (x64), but whose code is actually AArch64.
- SHA-256 of `DR34M.exe` is
  `4e53f2a273b2ee036f75f4e82c0c0b46abbe1ed8d833613a0e4d94721efc2203`, of the embedded DLL
  `65980025c30521423887c0823dd0fda7469599d22dd8b448469893e951d8b675`.
- The x64 wrapper drops the resource to a temp file, loads it with `LoadLibraryA` and reads
  `GetProcAddress("initialize")` / `("dispatcher")`. On a normal x64 machine the ARM64 instructions
  cannot execute natively, so the executable is analyzed statically or under an emulator.

What the DLL contains:

- Exports `initialize` and `dispatcher` lead to implementations at 0x1800026d0 and 0x180002758;
  the code is AArch64 and runs a small virtual machine on Windows fibers.
- `initialize(seed, spell, salt)` stores the seed at `0x18000ad3c`, the salt at `0x18000ad58` and
  copies the 16 input bytes to `0x18000ad40`.
- `dispatcher` decrypts 8 bytes of a hidden guest program from `.data` (offset `0xbd0`) using the
  current state, copies them into the fiber entry at `0x180001000`, switches to the fiber and lets
  them execute, then advances the state with a `madd` chain.
- Both projects share the same input verification logic: it mixes the two 64-bit halves of the input with
  rotations and the constants `0x9e3779b97f4a7c15`, `0xc2b2ae3d27d4eb4f`, `0x165667b19e3779f9`,
  then compares the results with `0x0f9d849b12b947da` and `0xabb410d8514796ac`.
- The default project (`seed 0x11223344`, `salt 0x85ebca6b`) decrypts a decoy message. The real
  project (`seed 0xea223344`, `salt 0xc2b2ae35`), whose constants sit in the padding of the `.dr34m`
  section, decrypts the flag with XTEA using the spell itself as the key.

The accepted `NIGHTMARESPELL` is `nN0IvjJzQO60pFdq`. The flag is obtained by XTEA-decrypting four
blocks with that spell as the key.

Files:

- `assets/DR34M.exe` - the challenge as shipped
- [scripts/solve_dr34m.py](scripts/solve_dr34m.py) - offline solver: extracts the DLL, recovers the hidden seed/salt pair,
  computes the spell and decrypts both the decoy message and the flag
- [scripts/emulate_vm.py](scripts/emulate_vm.py) - Unicorn-based AArch64 emulator with fiber switching, used to verify the
  flow and observe the decrypted flag in guest memory
- [evidence/](evidence/) - resource listing, solver output and emulator trace

The full solving path is in [solve.md](solve.md). The offline solver was independently rerun against the
original file; the hashes and masked output match the supplied evidence. The emulator trace ends in
an unmapped-memory read after the flag is visible, not a clean program exit.
