# Dream Away: the path to the solution

[Русская версия](solve.ru.md) | [Challenge overview](README.md)

## 0. The whole plan

Given: one file `DR34M.exe`, and a task text that only says "Welcome Sunless, to the nightmare,
Dreams are illusions, but perhaps this one has more to it than what meets the eye".

Goal: find the flag.

1. Look at the file and understand what kind of program it is.
2. Notice that the program carries a second executable inside and pull it out.
3. Find out that the inner executable is AArch64 code wearing an x64 header.
4. Read the exports and understand how the code is driven.
5. Recover the hidden program that the code executes piece by piece.
6. Invert the check on the input string and get the accepted password.
7. Decrypt what the program produces and check whether it is the flag.
8. When the first result turns out to be bait, find the second configuration hidden in the file and
   run that one instead.

## 1. What is given

Why this step: to pin down the artifact and its hashes, so every offset later belongs to a verified
copy.

```
$ file DR34M.exe
DR34M.exe: PE32+ executable for MS Windows 6.00 (console), x86-64, 6 sections
$ sha256sum DR34M.exe
4e53f2a273b2ee036f75f4e82c0c0b46abbe1ed8d833613a0e4d94721efc2203
$ ls -l DR34M.exe
-rw-rw-r-- 1 kali kali 40960 DR34M.exe
```

A console program of 40 KB for x64. The section table shows something worth noting right away:

```
$ objdump -h DR34M.exe | head -20
Idx Name      Size      VMA               File off  Algn
  0 .text     00001200  0000000140001000  00000400  ...
  1 .rdata    00001400  0000000140003000  00001600  ...
  2 .data     00000200  0000000140005000  00002a00  ...
  3 .pdata    00000200  0000000140006000  00002c00  ...
  4 .rsrc     00007000  0000000140007000  00002e00  ...
  5 .reloc    00000200  000000014000e000  00009e00  ...
```

The resource section is 28 KB out of 40 KB. For a console program that only prints a prompt this is a
lot, so the interesting part is almost certainly there.

## 2. The resources

Why this step: to see whether the file ships a payload, and if it does, to describe it precisely
instead of guessing.

The resource directory has exactly two entries:

```
$ python3 scripts/solve_dr34m.py assets/DR34M.exe --resources
RCDATA  id 0x65  lang 0x0000  RVA 0x70a0  size 0x6c00
MANIFEST  id 0x01  lang 0x0000  RVA 0xdca0  size 0x017d
```

The manifest is an ordinary `asInvoker` manifest. The RCDATA entry of 27 648 bytes is the payload, and
at file offset `0x2ea0` it starts with `4d 5a`, that is the letters `MZ`. So the executable
carries another executable.

Extract it:

```
$ python3 -c "open('dr34m_lib.dll','wb').write(open('assets/DR34M.exe','rb').read()[0x2ea0:0x2ea0+27648])"
$ file dr34m_lib.dll
dr34m_lib.dll: PE32+ executable for MS Windows 6.02 (DLL), x86-64, 9 sections
$ sha256sum dr34m_lib.dll
65980025c30521423887c0823dd0fda7469599d22dd8b448469893e951d8b675
```

## 3. A DLL that lies about its architecture

Why this step: the file says x64 but the disassembly does not look like x64, and this fork decides how
the analysis is done.

`file` trusts the header and calls the DLL x64. The disassembly says otherwise. The first bytes of the
`.dr34m` section, which is the first section of the image:

```
$ objdump -d -M intel --start-address=0x180001000 --stop-address=0x180001030 dr34m_lib.dll
180001000: 1f 20 03 d5   (bad)
180001008: fd 7b be a9   jnp 0x180002695
```

`objdump` cannot make sense of it. The same bytes as AArch64 decode into a function prologue:

```
$ python3 -c "
from capstone import *
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
code = bytes.fromhex('1f2003d5fd7bbea9')
for i in md.disasm(code, 0): print(i.mnemonic, i.op_str)"
nop
stp x29, x30, [sp, #-0x20]!
```

`stp x29, x30, [sp, #-0x20]!` is a typical AArch64 instruction saving the frame pointer and return
address. So the PE header says Machine `0x8664`, while the body is ARM64. Section names confirm the
same joke: `.dr34m`, `.hexpthk`, `.a64xrm`, where `a64` is there for a reason.

On a normal x64 Windows the ARM64 instructions cannot execute natively. The exact loader failure
mechanism depends on the environment. Therefore the file is analyzed statically and, to observe
execution, under an AArch64 emulator.

## 4. Exports and how the code is called

Why this step: the two export names are the entry points, and their call shape tells which values are
the parameters.

```
$ objdump -p dr34m_lib.dll | grep -A6 "Export Address Table"
[   0] +base[   1] 00005000
[   1] +base[   2] 00005010
$ python3 -c "
import pathlib
b = pathlib.Path('dr34m_lib.dll').read_bytes()
print(b[0x7a8a:0x7aa0])"
b'dispatcher\x00initia'
```

The two exports are `dispatcher` at RVA 0x5000 and `initialize` at RVA 0x5010. Their bodies are
trampolines into the ARM64 part:

```
$ python3 -c "
import pathlib
from capstone import *
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
d = pathlib.Path('dr34m_lib.dll').read_bytes()
for off in (0x2800, 0x2810, 0x2820):
    print(*[(hex(i.address), i.mnemonic, i.op_str) for i in md.disasm(d[off:off+16], 0x180005000 + off - 0x2800)], sep=chr(10))
"
```

The trampolines end with `b` into `0x1800026d0` and `0x180002758`, so those are the real bodies. See
`scripts/emulate_vm.py` for the emulation harness.

The main function of the x64 wrapper:

- finds the RCDATA resource by its identifier;
- writes it to a temporary file and calls `LoadLibraryA` on that path;
- asks for `initialize` and `dispatcher` with `GetProcAddress`;
- prints `Enter the NIGHTMARESPELL: ` and reads exactly 16 bytes;
- calls `initialize` once with the read buffer, then calls `dispatcher` in a loop until it returns
  `0x10`;
- prints `done`.

The failure branch prints `You have failed your first nightmare` if `LoadLibraryA` returns zero.
The default seed is `0x11223344` and the salt is `0x85ebca6b`, a MurmurHash3 multiplier. The
emulator calls the ARM64 implementation directly with seed, buffer pointer, salt and a zero fourth
argument.

## 5. The virtual machine on fibers

Why this step: `dispatcher` returns a number for a reason, and the numbers only make sense once the
mechanism is known.

`initialize`:

- writes the seed to `0x18000ad3c`;
- writes the salt to `0x18000ad58`;
- copies 16 bytes of the input into `0x18000ad40`;
- calls `ConvertThreadToFiber`, then `CreateFiber(0x100000, 0x180001000, &input)`.

The input is copied to a global buffer and a fiber is created whose entry is the beginning of the
`.dr34m` section. `0x180001000` is the same address that the first section starts at. Its initial
`nop` instructions are a place for patching.

`dispatcher` is one step of an interpreter:

1. It takes the current state from `0x18000ad3c` and searches for it in a table at `0x180009050`. Each
   entry there is eight bytes: a 32-bit state value and a 32-bit index. There are 366 entries. If the
   state is not found, the function returns `0x10`, which is exactly the value the wrapper waits for.
2. With the index it reads eight bytes from `0x18000abd0 + index * 8` and decrypts them by XOR with
   the four bytes of the state, repeated twice.
3. If the decrypted word is a branch (`0x14xxxxxx`) or a conditional branch (`0x54xxxxxx`), it changes
   the state to the branch target instead of executing anything. Conditional branches read the NZCV
   flags that the fiber stored in `0x18000ad5c`.
4. Otherwise it copies those eight bytes to `0x180001000`, calls `FlushInstructionCache` and
   `SwitchToFiber`. The fiber executes one or two real AArch64 instructions and yields back, then the
   state is advanced.

The state advance is built from the first instruction word with a chain of ten `madd` operations
using the salt:

```
h = salt * state + word
h = salt * h + word      (nine more times)
```

So the hidden program is a graph of states, and each state maps to one 8-byte instruction slot.
The guest program is ordinary AArch64 code executed through fiber switches. The buffer at
`0x18000ad40` also matters: the encrypted slot table runs from `0xbd0` to `0x1740` relative to
the data region, so the 16-byte input buffer sits inside that table and overwrites two slots. The
input therefore also touches the program itself.

## 6. The check on the input

Why this step: the guest program's first part is a test, and the test is invertible.

Tracing the beginning of the guest program gives this sequence. Registers `x5` and `x6` are loaded
from the two halves of the input, then three rounds of rotation, addition and XOR follow:

```
x5 = load64(input + 0)
x6 = load64(input + 8)
x5 = ror(x5 ^ x6, 13) + 0x9e3779b97f4a7c15
x6 = ror(x6 ^ x5, 27) + 0xc2b2ae3d27d4eb4f
x5 = ror(x5 ^ x6, 41) + 0x165667b19e3779f9
x5 = x5 ^ 0x0f9d849b12b947da
x6 = x6 ^ 0xabb410d8514796ac
test (x5 or x6) equals zero
```

The three constants are xxHash64 primes. The mixer is a custom three-round construction. The last
step requires both results to be exactly zero, which means the comparisons are invertible one by
one, from the end to the beginning:

```
u = rol(check_v - c3, 41) ^ check_w
r = rol(check_w - c2, 27) ^ u
l = rol(u - c1, 13) ^ r
input = l || r
```

All arithmetic is modulo 2^64. The accepted 16 bytes are `nN0IvjJzQO60pFdq`. The solver prints
them, and the supplied emulator analysis reports that this input follows the success path while an
incorrect input follows the failure path, builds `NAH` and `WRONG` and does not reach decryption.

`ror` and `rol` are inverses of each other; addition is unwound by subtraction, and XOR is its
own inverse. Once the order is known, the check is reversible without brute force.

## 7. The first result is bait

Why this step: the first thing the binary produces looks like a flag and is not one.

With the accepted input, the guest program continues. It loads five 64-bit blocks and runs XTEA
decryption, 32 cycles, delta `0x9e3779b9`, starting sum `0xc6ef3720`. The key is the spell itself.

The five blocks, in the order they are stored on the stack:

```
0x98664f87cb54d19f  0x0b3846a3970dcaba  0x464bd4ddd1862d8b
0xd16ef005f248dd2b  0x69cf2244fc27e05b
```

Decryption gives the following message, padded to 40 bytes:

```
n1ghtm4r3_sp3ll_st1ll_h0lds_y0u_tight
```

The program builds the two words `NAH` and `WRONG` in the failure path and the word `YAY` in the
success path, and finally resolves a function through the PEB module list to show the result.

The original solving notes record that submitting the first message was rejected. This is where the
task text starts to pay off: "perhaps this one has more to it than what meets the eye".
The message says the spell still holds you.

## 8. The second configuration hidden in plain sight

Why this step: if the first path is bait, another path has to exist, and the file is too small for it to
be far away.

The guest program is chosen by two numbers, the seed and the salt. The wrapper uses `0x11223344` and
`0x85ebca6b`. Since the program is a state graph built with the salt, a different pair can lead to
a different program. The question became whether the file contains a second pair.

The `.dr34m` section declares a virtual size of `0xc4` bytes and occupies `0x200` bytes on disk, so
the tail of the section is padding. It is not empty:

```
$ python3 -c "
import pathlib
d = pathlib.Path('dr34m_lib.dll').read_bytes()
pad = d[0x4c4:0x600]
print(hex(pad.index(b'\x1f\x20\x03\xd5')))
print(pad[0x70:0x8c].hex())"
0x70
1f2003d5e20303aa806886d24044bdf2a2c695d24256b8f2c0035fd6
```

Twenty-eight bytes of AArch64 after a long run of zeros. Decoded:

```
nop
mov  x2, x3
mov  x0, #0x3344
movk x0, #0xea22, lsl #16
mov  x2, #0xae35
movk x2, #0xc2b2, lsl #16
ret
```

Two constants are built: `0xea223344` and `0xc2b2ae35`. The high half `0xea22` resembles the author's
handle in the original notes. The second value is the second MurmurHash3 multiplier, right after
`0x85ebca6b`, which matches the first salt. This gives the second pair: seed `0xea223344`, salt
`0xc2b2ae35`.

The important fact is that the stub survives in the section padding. A deleted call site is a
possible explanation, not something established by the artifact alone.

## 9. Running the second program

Why this step: the second pair has to be fed to the same interpreter, and the difference in output
answers the question.

The emulator in `scripts/emulate_vm.py` builds the image by virtual addresses, stubs the imports, and
reimplements `SwitchToFiber` with two saved register contexts. Pointer authentication instructions are
patched to `nop` for this emulator. It calls `initialize` with the recovered pair and steps
`dispatcher` until it stops.

The supplied emulator log:

```
$ python3 scripts/emulate_vm.py assets/DR34M.exe --seed 0xea223344 --salt 0xc2b2ae35
initialize: ('OK', 0)
dispatcher steps: 2927, last=('ERR', 'Invalid memory read (UC_ERR_READ_UNMAPPED)')
0x381effc0 b'bi0sCTF{y0ur_n1..._1s_0v3r}'
```

The trace contains the result, but execution stops with an unmapped-memory read rather than a clean
exit. The original analysis attributes this to the guest attempting to resolve a user32 function
through the PEB, which the emulator does not implement. The error does not invalidate the independently
reproduced offline result.

The same input string is accepted here: the same three-round mixer and the same two constants to
compare against. What changed is the tail. Instead of the five decoy blocks this program stores four
different blocks:

```
0x7aa9aba9c38dcd95  0x1aa7c9cddcc54ab4  0xc8084208ce53f202  0x1e8cc593873790f4
```

The XTEA key is taken from the copy of the input saved before mixing, so the key is again the spell,
`nN0IvjJzQO60pFdq`.

## 10. The flag

The standalone solver, [scripts/solve_dr34m.py](scripts/solve_dr34m.py), reproduces the chain without
Unicorn: hash check, extraction of the DLL, location of the stub in the padding, decoding of the pair,
inversion of the mixer, and XTEA decryption of both block sets.

```
$ python3 scripts/solve_dr34m.py assets/DR34M.exe
exe sha256 : 4e53f2a273b2ee036f75f4e82c0c0b46abbe1ed8d833613a0e4d94721efc2203
dll sha256 : 65980025c30521423887c0823dd0fda7469599d22dd8b448469893e951d8b675
hidden stub: dll+0x534  seed=0xea223344  salt=0xc2b2ae35
spell      : nN0IvjJzQO60pFdq
decoy (A)  : n1ghtm4r3_sp3ll_st1ll_h0lds_y0u_tight
flag  (B)  : bi0sCTF{y0ur...1s_0v3r}
```

The script masks the result by default. The flag is the second decryption result: four blocks, 32
bytes including padding, not 40 bytes. The two lines of output side by side are the whole story
of the challenge: the decoy says the nightmare still holds you; the real one says it is over.

The offline solver and resource listing were rerun against the original artifact, with matching
hashes and output. The emulator trace is the agent's recorded evidence; Unicorn was not installed
in the independent review environment.

See [evidence/](evidence/) for the logs.

## 11. What did not work and why

- Running the executable. The ARM64 body is not natively executable on x64; static analysis and
  emulation are the appropriate routes.
- Patching the DLL header to ARM64 and loading it. A different machine type does not provide ARM64
  execution on an x64 host. Unicorn turned out to be the shorter path.
- Trusting the decrypted message as the flag. It looks like a flag body and is produced by real
  code, but it is bait. The reported rejection forced the search for a second configuration.
- Brute-forcing the spell. The mixer gives a unique pre-image; its inversion is a few lines.
- Looking only in the code of the DLL. The decisive stub is in the section padding.

## 12. In one paragraph

`DR34M.exe` is an x64 wrapper that carries an AArch64 DLL in its resources, and the DLL header lies
about the machine type. The DLL is a virtual machine built on Windows fibers: it decrypts a hidden guest
program slot by slot, executes each slot on a separate fiber and walks a state graph keyed by a salt.
The guest program tests the input with three rounds of rotate, add and XOR against two constants, and
the test inverts to the single accepted spell `nN0IvjJzQO60pFdq`. The default configuration decrypts a
message that says the spell still holds you, and that message is bait. The real configuration sits in
the padding of the `.dr34m` section as a stub containing the seed `0xea223344` and the salt
`0xc2b2ae35`; with that pair the same interpreter runs a second program that XTEA-decrypts four blocks
with the spell as the key and gives the flag.

## 13. Conclusions

- A section table is documentation: the virtual size against the raw size showed where the
  padding was, and the padding held the answer.
- A header can lie: `stp x29, x30, [sp, #-0x20]!` in a file that claims x64 is a decisive clue.
- Constants of a family are a fingerprint: `0x85ebca6b` and `0xc2b2ae35` are the two MurmurHash3
  multipliers, and seeing the second one next to the first supported the pair instead of guessing.
- A reversible check does not need brute force: rotations, additions and XOR unwind from the end
  to the beginning.
- Bait is part of the design. A rejection is useful evidence when it forces the next hypothesis.
