# Blinds (reverse / Android)

[English version](README.md) | [Задание](https://ctf.bi0s.in/challenge/35) | [Подробный путь решения](solve.ru.md)



> **Примечание к публикации:** `assets/libblinds.so` в GitHub — пустая заглушка из-за ограничения передачи бинарных данных. При независимой проверке использовался оригинальный файл из архива, все SHA-256 и четыре теста совпали. Для воспроизведения замените заглушку оригиналом из архива или извлеките библиотеку из APK командой `python3 scripts/extract_assets.py /path/to/blinds.apk`.

**bi0sCTF 2026 | Reverse Engineering | 100 баллов | Автор: b3ytii**

> Clown blinds, jokers lie, fools follow.

Выдан один файл `blinds.apk` (49 971 311 байт), Android-приложение. Формат флага — `bi0s{...}`. В задаче несколько правдоподобных проверок, но важные функции **подменяются при запуске**.

## Исходный файл

- SHA-256 исходного APK: `7f30e05928f559f4bcde3b28c071c254eda5ac299ae37a40dacfb7ec0acf552c`.
- `classes3.dex` содержит небольшие Java-классы `CardLayout`, `KeySchedule`, `ShuffleCore`, `Sealer` и `VaultEngine`.
- `libblinds.so` содержит нативную проверку, `JNI_OnLoad` и перехваты вызовов функций libc.
- `libfridagadget.config.so` включает скрипт `libfridagadget.script.so`, скомпилированный в QuickJS-байткод. В нём видны `mix_bytes`, `apply_mask` и классы, методы которых будут заменены.
- Если обратить преобразования из видимого Java-кода, получится **приманка** с неправильным префиксом `bios{...}`. Работающий путь проходит через Frida-хуки и даёт первую часть. Нативный код с подменёнными `rand`/`random`/`memcmp` даёт вторую.
- Скрипт соединяет части и отдельно проверяет каждую обратную операцию прямым расчётом: **50 из 50 байт** в обоих случаях. Отправка на платформу CTF в ходе этой проверки не выполнялась.

## Файлы в папке

| Путь | Назначение |
| --- | --- |
| `assets/classes3.dex` | Извлечённый из APK DEX с логикой проверки (7 232 байта) |
| `assets/libblinds.so` | Оригинальная нативная библиотека x86-64 (362 168 байт) |
| `assets/libfridagadget.script.so` | Оригинальный QuickJS-байткод Frida (971 байт) |
| `assets/libfridagadget.config.so` | Конфигурация Frida (135 байт) |
| `scripts/solve_blinds.py` | Полное офлайн-решение и прямая проверка |
| `scripts/inspect_qjs.py` | Анализ имён и сигнатур в QuickJS-байткоде |
| `scripts/extract_assets.py` | Извлечение небольших нужных файлов из APK |
| `scripts/test_solver.py` | Четыре регрессионных теста |
| `evidence/` | Вывод решателя с замаскированным флагом и проверка QuickJS |
| `solve.md`, `solve.ru.md` | Детальное объяснение на английском и русском |

Полный APK и большой бинарник Frida Gadget **не кладём в GitHub**. Четырёх небольших файлов в `assets/` хватает для воспроизведения. Запускать код самого APK не требуется.

## Как воспроизвести

```sh
python3 scripts/inspect_qjs.py
python3 scripts/solve_blinds.py
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

Если нужно заново извлечь файлы из оригинала:

```sh
python3 scripts/extract_assets.py /path/to/blinds.apk
```

По принятому в репозитории правилу скрипт по умолчанию маскирует флаг. Для показа результата **в своём терминале** используется `python3 scripts/solve_blinds.py --reveal`. В исходниках и опубликованном выводе полного флага нет.
