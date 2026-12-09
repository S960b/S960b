# Board of Directors (crypto / DKG threshold decryption)

Задача bi0sCTF 2026, категория Crypto, 100 очков, автор ch4n7u.
Решена на живом инстансе `nc 3.111.13.29 36563`.

Описание задачи: «The CEO of a multi-trillion dollar company just resigned and
the board of directors are seeking a new oppurtunistic candidate. Can you make
it in?» Ссылка на раздел «A construction» в
[eprint 2025/279](https://eprint.iacr.org/2025/279).

Что дано (в `assets/`):

- `src/chall.py` — TCP-сервис: регистрация, запросы «appeal» (сервер сам
  выдаёт по 4 доли расшифрования случайных честных участников), «unanimous
  approval» (проверяет доли и расшифровывает CEO-токен);
- `src/dkg.py` — пороговая схема DKG на P-256: ключи, доли
  `decryptionsharegen`, проверка `validatedecryptionshares`, `decrypt`;
- `src/position.py` — `CEO_TOKEN` (в раздаче — заглушка `f4k3_fl4g`);
- `Dockerfile`, `requirements.txt`.

Уязвимость: сервис позволяет зарегистрировать **злонамеренного клиента**
(`user=True`). Когда `request_board_appeal` выбирает `t-1` участников, в выборку
может попасть наш клиент — и тогда сервер ждёт от нас ввода доли через STDIN.
Клиент отвечает «маркерной» долей (нули / точка G), которая проходит в
`collect`, но не участвует в восстановлении. Повторяя 10 апелляций, собираем
наблюдения `(ei, xi_pprime, zi_pprime)` от честных участников в разных
контекстах; каждый `xi_pprime = xi_prime + ei*xi` с малым блайндером
`xi_prime < 2^184` — это линейное уравнение с малым шумом, которое ломается
через LLL/ближайший вектор. Из двух восстановленных секретов вычисляем точки
контекста `R, S`, подделываем валидные доли 5 участников, проходим
`validatedecryptionshares` и получаем расшифрованный CEO-токен (флаг).

Формат флага: `bi0sCTF{...}`.

**Статус флага:** получен с живого инстанса, задача на платформе отмечена
Solved. Флаг: `bi0sCTF{1_ju5t_h0p3_7h1s_ch4l1_w4s_3nj0y4b13_4t_7h3_l3a5t}`.

Полный путь решения — `solve.ru.md`.