# Chronos (Android / Reverse + Crypto + VM)

Задача bi0sCTF 2026, категория Android, 100 очков, challenge/36.
Решена полностью, флаг принят платформой: `bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}`.

Что дано: APK-приложение с «гримуаром» — Chaquopy (Python 3.10 в APK),
нативными библиотеками `libchronos.so` и `libsqlcipher.so`, assets
`grimoire.enc` и `grimoire.db`.

Описание пути решения (кратко):

1. APK распакован; ключевая логика в smali:
   - `ChronosActivity.work()`: Python-модуль `chronos_engine.recover(input)`
     (Chaquopy) возвращает три hex-значения `state:chronicle:seed`; далее
     Java собирает ключ и расшифровывает `grimoire.enc`;
   - `NativeBridge.deriveMaterial(st)`, `NativeBridge.runVm(sd,m,prog,ess)`;
   - `Sigil`: HKDF-подобный `stretch`, HMAC-SHA256 `bind`, AES-GCM `open`;
   - SQLCipher: `SELECT glyphs FROM scrolls WHERE ward='arcane' ORDER BY page`
     → `prog`; `SELECT essence FROM relics WHERE id=1` → `ess`.
2. 6 «рун» ввода восстановлены: `e273b2eb915c` (Python-флаг из Chaquopy).
3. `chronos_engine.py` (Python-модуль из Chaquopy) эмулируется/исполняется
   локально: `state, chronicle, seed`.
4. `chronos_derive_material` вызывается нативно через **LIBC-shim**
   (перехват всех libc-зависимостей) — получаем `m`.
5. Расшифровываем `grimoire.enc` (AES-GCM + HKDF/HMAC-SHA256,
   AAD `CHRONOS1`, ключ из `m` + `chronicle`) → пароль SQLCipher
   `8d4e985d0f97664c44cb9fd7ae2aaeaf`.
6. Открываем `grimoire.db` (SQLCipher 4096/256000/SHA512) → `prog.bin`
   (360 байт глифов) и `ess.bin` (32 байта essence).
7. Разбираем нативную VM `chronos_run_vm` (достаём 256-байтную таблицу
   опкодов T и таблицу рег-семантики) и пишем Python-эмулятор
   (`vmfix2.py`): `mem40 = bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}`.

Полное решение — в `solve.ru.md`. Скрипты — в `scripts/`, артефакты —
в `assets/`.