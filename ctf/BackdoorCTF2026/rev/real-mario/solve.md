# Real Mario: The Flag Was in the Game That Wasn't Supposed to Exist

[Overview](README.md) | [Solution](solve.md) | [Русский](solve.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Real%20Mario-27) | [Tournament](../../README.md)

*BackdoorCTF 2026 · Reverse Engineering · 456 points*

There is a particular kind of CTF challenge that refuses to stay inside its own category. You begin by reversing an executable. A little later you're playing a platformer. Then you find yourself staring at an old DOS screen, chasing a hexadecimal token, only to discover that the token is not the answer either.

**Real Mario was that challenge.**

It began with a simple premise from the organizers: a guy just wants to play the real Mario, but fake Marios are everywhere. That sounded like an invitation to find the correct binary. I didn't expect to discover *two* different games living inside the same executable—or that a mushroom picked up near the end of a level would invalidate an otherwise perfect-looking run.

![The whole journey, from the fake executable to the DOS finale](assets/screenshots/00-route-en.svg)

*Figure 1. An English route diagram reconstructed from the supplied visual walkthrough. Some stages were verified through code emulation rather than manual gameplay.*

## Act I. A 23 MB box that gives you five bytes

The starting archive contained a roughly **23 MB** `challenge.exe`. It read one input line, printed a prompt (`> `), then wrote a file named `Mario.exe`. There was already a five-byte decoy of that name in the original distribution; its entire content was just a string such as `flag5`.

Running the generator with arbitrary guesses produced more tiny files: `flag2`, `flag13`, `flag15`, `flag26` and similar nonsense. They weren't flags. They weren't even executables. They were the challenge's way of saying: *not this Mario*.

The breakthrough was the 32-character **Stage 1 Key**:

```text
a9f597a8c6860148b74406034b152096
```

With that input, the generator's output abruptly jumped from a handful of bytes to **51,712 bytes**, a valid PE32 program with SHA-256:

```text
709a943395ddd2fae89b042d7de23587efbb458927ab2d895c4d44b28ce81604
```

The generator was protected by obfuscated VM logic, but a small probe made the output distinction unambiguous. The repository includes [01_probe_challenge.py](scripts/01_probe_challenge.py) to test and identify the correct build. The larger generator itself is not included in GitHub; its size and checksum are preserved in [technical.md](technical.md).

**The first lesson:** don't assume a file's name tells you what it is. `Mario.exe` could be either a five-byte joke or the entire game, depending on how it was created.

## Act II. The executable with two lives

Looking at the 51 KB PE header exposed the next trick. Its `e_lfanew` field was **`0x1940`**. That is a very unusual distance from the beginning of a PE file to its Windows header. What occupied the gap between `0x40` and `0x1940`? About **6,400 bytes of genuine 16-bit DOS code**.

The same file had two personalities:

- On Windows, it was a **.NET WinForms platformer** with a blue sky, pipes, brick blocks, enemies, and a flagpole.
- In **DOSBox**, the DOS stub didn't display the usual “This program cannot be run in DOS mode” message. It became a working blue-screen Mario-like game with a HUD, keyboard controls, enemies and its own hidden token check.

![The DOS game at the beginning of level 24](assets/screenshots/02-dos-start.webp)

*Figure 2. Not an error message: the PE's 16-bit DOS stub is a playable level. Notice the `T:Token` command on its bottom row.*

We now had a reversing problem with a literal fork in the road. The .NET game could be played, but it also had an unexplained shortcut: press **`K`** to open **Unlock Ping-Pong Warp**. The dialog asked for two different things:

```text
Stage 1 Key (or key:win_tok)
DOS Win Token (16 hex from DOS Stage 2)
```

The Stage 1 Key was known. The second value had to come from DOS.

## Act III. Winning isn't always passing

The DOS game initially displayed **Level 24**, with 14 hidden coins and eight enemies. Movement was simple: `A/D` to move, `W` or Space to jump, `T` to enter a token, `R` to restart.

I tried actual DOSBox runs, and the results were misleading. A run that looked finished could show `COURSE CLEAR! LEVEL 24 COMPLETE!` and immediately follow it with **`You failed`**.

![DOS level 24: course clear, but the secret check failed](assets/screenshots/03-dos-failed.webp)

*Figure 3. “Course clear” was not the same as passing the hidden verification.*

The game also printed `WIN:` values after runs. Several were observed, including `43e7811fccc1abaa`, `anb6d6b10b07f62f`, and `13245a72d706cb27`. The fact that they changed with score, lives, coins, or other state was the clue: **they were not a fixed password**.

![Another DOS run, another state-dependent WIN token](assets/screenshots/08-dos-win-token.webp)

*Figure 4. A visible WIN token from a real DOSBox attempt. It is not the token that unlocks the warp.*

Instead of guessing which run would be accepted, the DOS code was emulated with **Unicorn**. Once the correct internal progress state was reconstructed, the game wrote:

```text
WIN:a9fd0a7f8b5304fc
```

That gave the missing **16-hex DOS Win Token**:

```text
a9fd0a7f8b5304fc
```

The reproducible emulator and DOS-check instrumentation are in [04_emu_dos_check.py](scripts/04_emu_dos_check.py). This value was recovered by emulation and state analysis, **not** by claiming a perfect manual DOSBox run.

## Act IV. The door marked K

Back in the Windows version, pressing `K` now made sense. We supplied the Stage 1 Key and the DOS Win Token. The application computed a SHA-256 digest of `key:token`, derived encryption and MAC keys, checked a tag and decrypted a **64-byte AES-CTR warp blob**.

The decrypted configuration described a secret level: **Level 37**, nine required coins, eight enemies, and a particular power-up location.

The game announced the change in its title: `Mario Level 24 [WARP UNLOCKED]`. Before leaving Level 24, Mario had to become big, reach tile **(22, 10)** and press `S` or Down. The destination wasn't the expected next level. It was:

**WARP STAGE 1 — LEVEL 37.**

![The regular Windows level 24 course-clear screen](assets/screenshots/04-winforms-clear.webp)

*Figure 5. The ordinary Level 24 victory screen. Until the warp is unlocked, this is where the apparent journey ends.*

## Act V. The mushroom that ruined a perfect run

Level 37 is the chapter I would put at the center of this story. It was tempting to think the HUD gave the whole success condition:

```text
OBJ C:9/9  E:FF/FF
```

Nine coins collected. All eight enemies defeated. The flagpole reached. Surely that should be enough?

It wasn't.

![Level 37 with extra coins; the visible objectives still look complete](assets/screenshots/05-warp-extra-coins.webp)

*Figure 6. Nine required coins and every enemy can be accounted for, while extra pickups still invalidate the hidden test.*

We had several frustrating runs. One showed **10,080 points and 11 coins**; another reached **10,360 points with exactly nine coins**. A later one displayed **9,100 points, C:9/9 and E:FF/FF**, and still ended in an ordinary `COURSE CLEAR`.

![Level 37 after a 9,100-point run: the warp still doesn't advance](assets/screenshots/06-warp-two-mushrooms.webp)

*Figure 7. The visible counters are satisfied. The missing clue is in an invisible piece of state.*

A little arithmetic exposed the hidden mistake. With **350** time units left, the final score of 9,100 implied a score of **5,600 before the time bonus**:

```text
9,100 − (350 × 10) = 5,600
```

The expected pickups were worth 1,800 (nine coins), 800 (eight enemies), 1,000 (flagpole), and 1,000 (the required mushroom): **4,600 total**. The extra 1,000 points were suspicious: the run had picked up **a second mushroom**.

That second power-up was the trap. The game didn't merely require Mario to be big. It recorded **where the last mushroom had been collected**. The correct block was at **(13, 9)**. Collecting another mushroom near the castle at **(107, 9)** overwrote the recorded coordinates and made the hidden `CLR1` check fail.

There were additional invisible constraints: exactly the nine correct coins, without picking up extra coins on the route, plus the eight enemies, the big state and the flagpole. The intended coins were at row 8, columns 21–23; row 7, columns 38–40 and 54–56.

![A Level 37 run with many extra coins](assets/screenshots/07-warp-extra-coins.webp)

*Figure 8. `COINS x23` while the objective shows `C:9/9`: the visible objective is not the whole rule.*

This is the part that makes the challenge more than a gimmick. The game **told us the truth but not the whole truth**. The HUD was an incomplete witness. The real check lived in private counters and coordinates in the program's state.

## Act VI. One more hidden level—and a token that isn't a flag

With the `CLR1` state understood, the next stage was **WARP STAGE 2 — LEVEL 11**. Its rules were even more exact:

- **11 required coins**, all at column 92 or greater: row 6, columns 92–98 (seven coins), and row 7, columns 111–114 (four coins).
- **Eight enemies** (the level data place them around columns 14–15 and 113–116).
- The mushroom at **(26, 7)**, not the decoy block at **(76, 3)**.
- Finish big and touch the flagpole. No wrong coins from rows 5/7 elsewhere.

The full level layout and the encrypted configurations were reconstructed from XOR-obfuscated .NET FieldRVA tables. For a table index `idx = level − 1`, the map data used:

```python
plain[i] = raw[i] ^ 0x18 ^ ((idx * 55 + i * 29) & 0xff)
```

The detailed solver in [03_real_mario_solver.cs](scripts/03_real_mario_solver.cs) invoked the game's own checks and state transitions with .NET reflection in a 32-bit process. This recreated the successful Level 37 and Level 11 path without pretending to have manually completed the entire second warp. [05_decode_levels.py](scripts/05_decode_levels.py) shows how the map bytes were decoded.

After the state sequence `WARP0 → CLR1 → CLR2`, the game computed a digest chain. If `F98 = SHA256(stage1_key + ':' + dos_win_token)` and `F99` is the final state hash, the game selected the first **16 bytes** of:

```text
SHA256(F98 || F99)
```

The resulting **32-hex DOS TOKEN** was:

```text
c0a61437ecfb8eb48f3de667b87f7fc3
```

That was another surprise. After a generator, a Windows game, a DOS game and two hidden warps, we were *still holding a token rather than the flag*.

## Act VII. Back where we started

The last step brought us back to DOS. Press `T` to open `TOKEN (32 hex):` and provide the new token, or pass it as an argument to the DOS program.

The 16-bit code's checker at **offset `0x683`** evaluated more than the token string. Its successful path also required three progress stages, 14 coins, eight defeated enemies, the finish state, all three progress bits set (`7`), and a final height of at most 240.

With the correct conditions and token, the DOS routine wrote the flag to the output buffer at **`0x2957`**. The source PDF records that this final flag was **accepted by the CTF platform**. For consistency with the other public write-ups in this repository, the published value is masked:

```text
flag{p1n...1p3}
```

The checks can be inspected with [04_emu_dos_check.py](scripts/04_emu_dos_check.py), while [06_verify_token.py](scripts/06_verify_token.py) recomputes the token from the saved hashes. The published package includes the exact 51,712-byte game; the large original generator is documented but not included.

## What I would remember

I started looking for the *real Mario* and found a PE file that could be a Windows game or a DOS game depending on who executed it. I thought I had won when the screen said `COURSE CLEAR`. I thought I had won again when the HUD said `C:9/9 E:FF/FF`. Both times the program had one more condition I hadn't seen.

The best moment wasn't entering the final token. It was understanding why **two mushrooms were worse than one**. A score that seemed like progress had turned into evidence of the bug in my own run.

That is what reverse engineering feels like at its best: moving from *“the game says I failed”* to *“I can explain exactly which hidden state made it fail.”*

---

### Reproduce the research

The [technical appendix](technical.md) preserves the unabridged reverse-engineering notes, recovered field IDs, encrypted blob structure, state hashes, DOS offsets and emulator steps. The six [original scripts](scripts/) and [screenshots](assets/screenshots/) are supplied. None of the live challenge services was recontacted for this publication. The 12-page visual PDF and the original source archives were used as input evidence; the public screenshots are optimized copies, not fabricated game scenes.
