# ReportForge (Misc / Web + Privilege Escalation)

[Russian version](README.ru.md) | [Detailed solution](solve.md) | [Challenge](https://ctf.bi0s.in/challenge/24)

**bi0sCTF 2026 | Miscellaneous | 200 points (two flags × 100) | Authors: xl0rnr & krxlol | Solved**

> ReportForge is an internal report-management portal used by an analytics team to create, organize, and share reports. Start with the app, explore how it works, and find your way to root.

## Attack chain

1. Exposed `/.git/` directory reveals the Flask application's source code and its HMAC signing secret.
2. Report backup import verifies the signature and then calls `pickle.loads`. With the leaked key, a malicious signed `.rfbak` file provides code execution as `www-data`.
3. The `analyst` cron job `process-queue.sh` inserts an attacker-controlled `output_name` into `sh -c` without shell quoting. A writable spool `.job` gives code execution as `analyst`.
4. Read `/home/analyst/user.txt` for the first flag.
5. The root-owned `reportd` process listens on a Unix socket accessible to group `analyst`. The `1001|WRITE|<path>|<data>` protocol allows writing arbitrary files as root, including a cron definition.
6. Use the root cron job to expose the root-only flag.

## Accepted flags

```text
Flag 1 (analyst): bi0sctf{1053a748f29154f4cbcd8a00ffe47a54}
Flag 2 (root):    bi0sctf{b749cecbb23077ada41fd043e8a2a1e4}
```

Both were accepted by the challenge platform. The live instances used ports `35857` and `42735` on `3.111.13.29`.

The archive contains reconstructed `assets/src/app.py`, Jinja templates, the signed backup payload `assets/signed2.rfbak`, extracted root-daemon binaries `assets/reportd.bin` and `assets/reportd_full.bin`, the attack scripts in `scripts/`, and `FLAGS_reportforge.txt`. Full step-by-step analysis: [solve.md](solve.md).
