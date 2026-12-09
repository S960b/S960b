# Clash Bandit (pwn / smart contracts)

[Русская версия](README.ru.md) | [Challenge](https://ctf.bi0s.in/challenge/27)

**bi0sCTF 2026 | 100 points | Smart contract security**

The challenge supplied a Solidity treasury, an execution module, a bootstrap contract and a private Ethereum test instance. The objective was defined by the player's balance exceeding 100 ether on the challenge instance.

## Audit finding

The treasury's direct execution entry point lacks caller authorization. The reentrancy guard does not enforce permissions, and the restrictions on the module-based path do not protect the direct path. This is a critical broken-access-control finding.

The supplied source was reviewed statically. The team recorded a solve, but the original transaction receipt and balance logs were not retained. No live transaction was repeated during this review.

## Repository contents

- [solve.md](solve.md): technical findings, reasoning, verification limits and remediation.
- [assets/](assets/): source inventory and selected original non-sensitive reference files.
- [scripts/](scripts/): two working offline review utilities and an inventory of the original tooling.
- [evidence/](evidence/): review status and available evidence.

The original archive remains separate. Live endpoints, credentials, operational exploit scripts and transaction instructions are not included in this public audit edition.

Flag format: `bi0sctf{...}` (masked).

Start with the [step-by-step analysis](solve.md). Run `python3 scripts/check_setup.py` from the write-up directory.
