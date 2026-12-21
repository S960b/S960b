# BackdoorCTF 2026

[Русская версия](README.ru.md)

- **Dates:** December 19, 2026, 12:00 UTC – December 20, 2026, 12:00 UTC (24 hours)
- **Format:** Online Jeopardy / task-based CTF
- **Organizer:** [InfoSecIITR](https://infoseciitr.in/), the information security team at IIT Roorkee
- **Presented by:** InfoSecIITR × exabite.ai
- **Platform:** https://backdoor.infoseciitr.in/
- **Categories:** Web, Crypto, Pwn, Rev, Forensics, and Misc (with additional challenge-specific categories)
- **Divisions:** Open (LLM-assisted), Human-Led (low-LLM), and IITR Teams
- **Flag format:** Challenge-specific, for example `flag{...}` in ChainVote

BackdoorCTF is the annual flagship security competition organized by InfoSecIITR. The 2026 event ran online and used a Jeopardy-style scoreboard.

## Repository layout

Write-up structure:

```text
<category>/<challenge>/
  README.md       English challenge overview
  solve.md        Full English solution and reasoning
  README.ru.md    Russian challenge overview, where available
  solve.ru.md     Russian solution, where available
  scripts/        Actual solvers and tools
  assets/         Original challenge handouts and source
  evidence/       Sanitized output or verification notes
```

English `README.md` and `solve.md` are the primary versions. Original Russian files are retained where supplied. Flags and live-service hostnames may be masked in published materials. Solvers and challenge assets are preserved; never substitute invented artifacts or claim a run was repeated without evidence.

Write-ups were prepared after the competition finished.

## Solved challenges

These five tasks were reported as solved by the player. **Points below are the amounts shown in the player's solve history**, not necessarily the challenge's initial or final static value: ChainVote's archived handout, for example, says "500 points" while the solve-history entry says **239**.

| Challenge | Category | Points earned | Write-up |
| --- | --- | ---: | --- |
| [SnipStash](https://backdoor.infoseciitr.in/challenges#SnipStash-34) | Web | 473 | [Write-up](web/snipstash/) |
| [Clearloom](https://backdoor.infoseciitr.in/challenges#Clearloom-35) | Web | 452 | [Write-up](web/clearloom/) |
| [Real Mario](https://backdoor.infoseciitr.in/challenges#Real%20Mario-27) | Rev | 456 | [Write-up](rev/real-mario/) |
| [Gift Wrapper](https://backdoor.infoseciitr.in/challenges#Gift%20Wrapper-3) | Web | 484 | [Write-up](web/gift-wrapper/) |
| [Chainvote](https://backdoor.infoseciitr.in/challenges#Chainvote-18) | Crypto | 239 | [Write-up](crypto/chainvote/) |

The solve-history timestamps were December 19–20, 2026. Challenge values reflect the state in the provided history and may differ from earlier metadata.
