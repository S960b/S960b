# Real Mario — A Game Hidden Inside a Game

[Overview](README.md) | [Solution](solve.md) | [Русский](README.ru.md) | [Challenge](https://backdoor.infoseciitr.in/challenges#Real%20Mario-27) | [Tournament](../../README.md)

**BackdoorCTF 2026 | Reverse Engineering | 456 points earned | Solved**

> A 23 MB executable. A five-byte fake Mario. One 51 KB file that is simultaneously a Windows game and a DOS game. Two secret warp stages. And a final answer that takes us back to where we started.

![Real Mario: the route from the archive to the hidden DOS finale](assets/screenshots/00-route-en.svg)

*A reader-friendly English map of the route, based on the supplied PDF and technical notes.*

This is the story of **Real Mario**, one of the most memorable reverse-engineering tasks from BackdoorCTF 2026. Its challenge description is deceptively simple: someone just wants to play the real Mario, but there are fake Marios everywhere.

The plot twists are technical, not fictional. The initial `Mario.exe` can be a tiny decoy. The actual generated program contains both **.NET WinForms gameplay** and a **working 16-bit DOS game in the PE/DOS stub**. The first victory is a trap: passing level 24 only reveals another set of conditions, and finishing level 37 with the right visible counters still does not guarantee success.

## Choose your reading path

- **[Read the illustrated story](solve.md)**: a narrative walk-through, with original screenshots from the investigation, the false leads, and the final chain.
- **[Study the full technical notes](technical.md)**: method and field IDs, hashes, cryptography, level-table decoding, memory offsets, and checks.
- **[View the original solvers](scripts/)**: six scripts spanning generator probing, AES-CTR, .NET reflection, DOS emulation, level decoding, and token verification.
- **[View the screenshots](assets/screenshots/)**: extracted from the supplied visual walkthrough and optimized for GitHub.
- **[Читать по-русски](solve.ru.md)**: the same story in Russian, plus [technical notes](technical.ru.md).

## The route (spoiler-light)

| Stage | What changes |
| --- | --- |
| The fake executable | The big generator finally produces a valid 51,712-byte `Mario.exe`. |
| The strange PE header | The Windows program also contains a complete 16-bit DOS game. |
| DOS Level 24 | An emulated win state produces the 16-hex DOS Win Token. |
| The `K` dialog | Stage 1 Key + DOS Win Token decrypt the hidden warp configuration. |
| WARP STAGE 1 · Level 37 | Exact coins, enemies, and **one specific mushroom** matter. |
| WARP STAGE 2 · Level 11 | A second set of strict conditions yields a 32-hex DOS TOKEN. |
| Back to DOS | The token, game-progress state, and final DOS checker produce the accepted flag. |

**Evidence note.** The accompanying 12-page PDF reports that the platform accepted the final flag. In this public repository, the final flag is intentionally masked as `flag{p1n...1p3}`. The completed manual gameplay, partial DOS runs, Unicorn emulation, and .NET reflection-based state simulation are distinguished in the full article; not every hidden level was completed end-to-end by hand.

## Supplied files

The original challenge archive reportedly contained `challenge.exe` (23,301,120 bytes) and a placeholder named `Mario.exe`. The **51,712-byte generated game**, which the reverse engineering uses, is preserved at [assets/Mario.exe](assets/Mario.exe) (SHA-256 `709a943395ddd2fae89b042d7de23587efbb458927ab2d895c4d44b28ce81604`). The 23 MB generator is not committed; its SHA-256 is `d298e10aa1ba8f23db1f9ee97ae8ee845d79852eb62a6dbe5486badc7f63196f`.

This write-up was reconstructed from the submitted `real-mario-writeup.zip`, the 12-page `mario.pdf` and its accompanying screenshots. See [technical.md](technical.md) for all recorded values and how to reproduce the checks.
