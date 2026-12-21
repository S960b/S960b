# Clearloom (web)

[Описание](README.ru.md) | [Решение](solve.ru.md) | [English](README.md) | [Задание](https://backdoor.infoseciitr.in/challenges#Clearloom-35) | [Турнир](../../README.ru.md)

**BackdoorCTF 2026 | Web | 452 полученных баллов | Решено**

Clearloom - API рекламной clean-room платформы. Публичная точка входа - edge-прокси перед
Flask-приложением; приложение общается с внутренним координатором, который агрегирует
конверсии и хранит запечатанный attestation bundle. Консоль оператора обслуживается через
тот же edge.

Что видно из исходников:

- `server.py` реализует регистрацию и вход, кампании, батчи отчётов, DP-задачи и
  операторский маршрут импорта `/api/v2/operator/attestations/import`.
- Операторский маршрут закрыт правилом на edge по пути, хотя сам обработчик Flask
  проверяет только обычную авторизованную сессию.
- `validate.py` проверяет URL реестра по небольшому allowlist хостов и затем сам скачивает
  его через `requests.post(..., allow_redirects=False)`.
- `attest_seal.py` описывает attestation bundle: LWE-инстанс с `m=130`, `n=100`,
  `q=1048583`, тернарным секретом из `{-1,0,1}^100`, границей ошибки `16` и
  `sealed_flag`, зашифрованным ChaCha20-Poly1305 под ключом, полученным из секрета через
  HKDF-SHA256.

Цель: через операторский импорт достучаться до внутреннего координатора, получить
attestation bundle, восстановить тернарный секрет `s` из LWE-инстанса, расшифровать
`sealed_flag` и получить флаг в формате `flag{...}`.

В условии выдан хост и порт; в райтапе живой хост замаскирован как `<host>`.
Задача состоит из двух частей: web-цепочки (обход edge и SSRF) и атаки на решётку для
LWE-бандла.

Файлы:

- `assets/clearloom-handout.zip` - исходный архив условия
- `assets/clearloom/` - распакованные исходники: `server.py`, `validate.py`,
  `attest_seal.py`, `requirements.txt`
- `scripts/exploit.py` - обход пути на edge, сборка SSRF-URL и получение бандла
- `scripts/lll_int.py`, `scripts/lattice_tools.py` - точная целочисленная LLL-машинерия
- `scripts/bkz_solve.py` - построение решётки и BKZ-подобная редукция для `s`
- `scripts/unseal.py` - HKDF + ChaCha20-Poly1305
- `scripts/README.md` - как скрипты связаны между собой

Полный путь решения описан в `solve.ru.md`.
