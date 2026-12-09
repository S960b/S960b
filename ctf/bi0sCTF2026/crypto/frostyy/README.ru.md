# frostyy (Crypto)

Задача bi0sCTF 2026, категория Crypto, challenge/9, автор **4nk1th**.
Решена на живом инстансе (`3.111.13.29:39145`, порт замаскирован;
инстансы платформы завершены после окончания CTF).

Описание: «Can you forge a FROST2 signature as a malicious leader with a few
(< threshold) compromised parties?»

Суть: FROST2-подобная схема подписи (`n=4`, `threshold=3`). Сервис выдаёт
доли двух скомпрометированных участников, по одному PPO-токену на каждого
честного и одну частичную подпись честного `h0`. Атака злонамеренного лидера:
подделка nonce-коммитмента `c0` делает агрегированный `R` степенью
`rho = λ(h0,T)·λ(h0,S)^{-1}` от честного commitment'а, после чего одна честная
частичная подпись + две скомпрометированные доли собираются в полную подпись,
проходящую `verify` (и не попадающую под антитривиальную проверку).

**Флаг (получен из фактического вывода живого прогона):**

```
bi0sCTF{frost2_ts_uf_3_a_malicious_leader_can_turn_one_honest_partial_sign_and_compromised_shares_into_a_full_forgery}
```

Состав архива:

- `assets/chall.zip` — исходный хэндаут задачи;
- `assets/frostyy/README.md` — описание от автора;
- `assets/frostyy/src/challenge.py` — меню-обёртка сервиса;
- `assets/frostyy/src/frost2.py` — реализация схемы FROST2;
- `assets/frostyy/src/Dockerfile` — обёртка socat (порт 6000);
- `scripts/solve.py` — рабочий эксплойт (только stdlib Python);
- `solve.ru.md` — полный путь решения с выводом формул;
- `FLAG_frostyy.txt` — флаг.

Полный путь решения — `solve.ru.md`.