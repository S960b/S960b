# ReportForge (Miscellaneous / Web + PrivEsc)

Задача bi0sCTF 2026, категория Miscellaneous, 200 очков, авторы xl0rnr & krxlol.
Решена полностью на живых инстансах (рабочие порты `3.111.13.29:35857` и
`3.111.13.29:42735`; адреса ниже замаскированы).

Описание: «ReportForge is an internal report-management portal used by an
analytics team to create, organize, and share reports. Start with the app,
explore how it works, and find your way to root.»

**Задача двухфлаговая (2 × 100):**

1. **Flag 1 (app → analyst)** — `bi0sctf{1053a748f29154f4cbcd8a00ffe47a54}`
   (прочитан из `/home/analyst/user.txt`).
2. **Flag 2 (root)** — `bi0sctf{b749cecbb23077ada41fd043e8a2a1e4}`
   (прочитан из `/root/...` через root-запись reportd'ом).

Оба флага были *приняты платформой* (первый — `isAccepted: true` через
GraphQL submit, второй — диалог «Flag Accepted … awarded 100 points» на
`/challenge/24`).

Состав архива:

- `assets/src/app.py` — реконструированный исходник Flask-приложения
  (получен из открытого `.git/`);
- `assets/src/templates/` — шаблоны Jinja;
- `assets/signed2.rfbak` — реальный подписанный pickle-RCE-пейлоад
  (пример формата `HMAC.base64(pickle)`);
- `assets/reportd.bin`, `assets/reportd_full.bin` — вытащенный бинарь
  root-демона `/usr/local/sbin/reportd`;
- `scripts/` — рабочие скрипты: git-дамп, генераторы подписанных pickle,
  эксплойты стадий, root-эскалация через reportd;
- `solve.ru.md` — полный путь решения;
- `FLAGS_reportforge.txt` — оба флага.

Полный путь решения — `solve.ru.md`.