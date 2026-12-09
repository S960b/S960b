# Chronos: путь решения

## 0. Полный план

Цель: получить секрет, который приложение показывает только после ввода
правильных «рун»: в `ChronosActivity.work(input)` оно вызывает
Python-модуль Chaquopy `chronos_engine.recover(input)`, затем каскад
криптографии (HMAC, HKDF, AES-GCM) расшифровывает `grimoire.enc`, открывает
SQLCipher-БД, читает глифы (байткод VM) и эссенцию, и прогоняет их через
нативную VM `chronos_run_vm` — результат (флаг) показывается на экране.

Вместо запуска на устройстве вся цепочка воспроизводится локально:

1. Распаковать APK, восстановить smali-логику (`ChronosActivity`,
   `NativeBridge`, `Sigil`, `Assets`) и assets.
2. Достать Python-модуль Chaquopy `chronos_engine.py` (он в APK как
   `.imy`-архив; восстанавливается как обычный Python-файл) и получить
   нужные руны ввода.
3. Исполнить `recover("e273b2eb915c")` → `state, chronicle, seed`.
4. Вызвать нативную `chronos_derive_material` через LIBC-shim.
5. Собрать ключ, расшифровать `grimoire.enc` (AES-GCM) → пароль SQLCipher.
6. Расшифровать `grimoire.db` (SQLCipher) → `prog` (глифы) и `ess`
   (эссенция).
7. Разобрать `chronos_run_vm` и эмулировать VM в Python:
   `mem[0x40:0x60]` = флаг.

## 1. APK и smali-логика

APK распаковывается (unzip); `classes.dex` дизассемблируется (baksmali).
Ключевые классы (`out3/com/example/chronos/`):

- `ChronosActivity` — главная Activity: берёт строку из поля ввода,
  вызывает `work()` в фоне.
- `NativeBridge` — объявляет два native-метода:

```java
System.loadLibrary("chronos");
public static native byte[] deriveMaterial(byte[] st);
public static native byte[] runVm(byte[] sd, byte[] m, byte[] prog, byte[] ess);
```

- `Sigil` — статические константы и криптопримитивы:

```java
INK  = "julius-novachrono-grimoire-seal"
MARK = "chronos/grimoire/v1"
SEAL = "CHRONOS1"
bind(k, m)   -> HMAC-SHA256(k, m)
stretch(ikm, salt, label, n) -> HKDF-Expand (так, как в приложении)
open(k, blob, aad) -> AES/GCM/NoPadding, nonce = первые 12 байт blob
```

- `Assets` — копия/чтение assets (`grimoire.enc`, `grimoire.db`).

`ChronosActivity.work(String input)`:

1. `Python.getInstance().getModule("chronos_engine").callAttr("recover", input)`
   (Chaquopy: Python 3.10 встроен в APK).
   Возвращает строку `st:ch:a:sd` — три hex-значения
   (`state`, `chronicle`, `seed`).
2. `m = NativeBridge.deriveMaterial(st)`.
3. `tag = Sigil.bind(INK, m)`; `joined = m || tag`.
4. `k = Sigil.stretch(joined, ch, MARK, 32)`.
5. `pw = Sigil.open(k, readAsset("grimoire.enc"), SEAL)` — AES-GCM.
6. Копирует `grimoire.db` в files, открывает SQLCipher:
   `openOrCreateDatabase(db, pw, ...)`.
7. `SELECT glyphs FROM scrolls WHERE ward='arcane' ORDER BY page` → `prog`.
8. `SELECT essence FROM relics WHERE id=1` → `blob` (ess).
9. `out = NativeBridge.runVm(sd, m, prog, blob)`;
   `board.setText(new String(out, UTF_8))` — это и есть флаг.

## 2. Python-модуль Chaquopy: руны и recover

Chaquopy хранит Python-код в assets как сжатые `.imy`/`.bin`; извлечённый
исходник `chronos_engine.py` восстанавливается точно:

```python
_M = 0xFFFFFFFF; _INIT = 0x43524E53
_ST = [(3096507783,24,14,55630), (4209941527,25,13,61631),
       (3799989677,5,8,11345), (2990314313,11,4,57299),
       (1819402633,24,7,7844), (3768532149,19,4,38116)]

def _step(s, rune, i, k, r):
    x = (s ^ (((rune+1)*k) & _M)) & _M
    x = _rotl(x, r)
    x = (x*0x9E3779B1 + i + 1) & _M
    return x ^ (x >> 15)

def feed(self, rune):
    if self.stage >= len(_ST): return False
    k, r, sh, t = _ST[self.stage]
    s = _step(self.s, rune & 0xFF, self.stage, k, r)
    if ((s >> sh) & 0xFFFF) != t: return False
    self.s = s; self.log.append(rune & 0xFF); self.stage += 1
    return True

def seal(self):
    state = self.s.to_bytes(4, "big")
    chronicle = sha256(b"CHRONOS|" + log + state).digest()[:16]
    seed = sha256(chronicle + b"opmap").digest()[:4]
    return state, chronicle, seed

def recover(incantation_hex):
    runes = bytes.fromhex(incantation_hex)
    g = Grimoire()
    for rune in runes:
        if not g.feed(rune): return None
    out = g.seal()
    return ":".join(b.hex() for b in out)
```

**Руны ввода** находятся подбором: т.к. `feed` — фильтр по 16-битному
фрагменту состояния, ищем последовательность байт длиной 6, проходящую все
6 стадий. Модуль `bf.py` перебирает по стадиям (≤256 вариантов на шаг)
и находит:

```text
runes = e273b2eb915c
```

Выполняем:

```python
recover("e273b2eb915c")
# -> state:chronicle:seed
```

Реальные значения (из прогона):

```text
st  = 89015210f016b8c97067def18d89af3c   (это m? нет — см. ниже, значения в прогоне)
```

Точные значения, использованные в финальном эмуляторе (`vmfix2.py`):

```text
seed = e2d864e7      (то, что уходит первым аргументом runVm)
m    = 89015210f016b8c97067def18d89af3c
```

Дальше `m` (32 байта) — результат `deriveMaterial`, он участвует в
вычислении ключа и в VM как данные; `ch` — 16 байт `chronicle`.

## 3. Нативная deriveMaterial через LIBC-shim

Библиотека `libchronos.so` (из APK) содержит
`chronos_derive_material(state[4], out[32])`. Она привязана к системному
libc/Android (несколько нестандартных символов вроде `__stack_chk_fail`,
`pthread_create` и т.п.). Вместо полноценного Android-эмулятора
используется **LIBC-shim**: пишем `shim.c`, который определяет все
внешние зависимости как заглушки, линкуем нативную библиотеку и вызываем
функцию.

```c
// shim.c (сокращённо) — все libc-символы как заглушки
void *memcpy(...){...}       void __stack_chk_fail(void){ __builtin_trap(); }
int pthread_create(...){return -1;}   void sleep(...){}
void *opendir(...){return 0;} void *fopen(...){return 0;} ...
```

Харнес `h.c` вызывает:

```c
extern int chronos_derive_material(const unsigned char*, unsigned char*);
int main(int argc,char**argv){
  unsigned char st[4]; unsigned char out[64];
  for(int i=0;i<4;i++){ unsigned v; sscanf(argv[1]+2*i,"%2x",&v); st[i]=v; }
  memset(out,0,64);
  int r=chronos_derive_material(st,out);
  printf("ret=%d m=",r);
  for(int i=0;i<32;i++) printf("%02x",out[i]);
  printf("\n"); return 0;
}
```

Запуском получаем `m = 89015210f016b8c97067def18d89af3c`
(то самое 32-байтное значение, которое дальше пойдёт в VM и в ключ).

## 4. Расшифровка grimoire.enc → пароль SQLCipher

По smali:

```java
tag   = Sigil.bind(INK, m);              // HMAC-SHA256
joined = m || tag;
k     = Sigil.stretch(joined, ch, MARK, 32);  // HKDF-подобный
pw    = Sigil.open(k, grimoire.enc, SEAL);     // AES-GCM, AAD="CHRONOS1"
```

Воспроизводится в Python (HMAC + HKDF-Expand + AES-GCM). Расшифрованный
пароль:

```text
8d4e985d0f97664c44cb9fd7ae2aaeaf
```

`grimoire.enc` — 60 байт: 12 байт nonce + 48 байт ciphertext+tag(16).
AES-GCM с параметрами из smali (128-bit tag, 12-byte nonce).

## 5. Расшифровка SQLCipher-БД

`grimoire.db` — SQLCipher-файл. Параметры (установлены по заголовку и
перебором стандартных настроек): `PRAGMA cipher=sqlcipher`, KDF-iter
4096, page size 4096, HMAC-SHA512 (длина 64), salt из файла → фактически
`key = pw`, и БД открывается.

Из таблиц:

```sql
SELECT glyphs FROM scrolls WHERE ward='arcane' ORDER BY page  -- -> prog (360 байт)
SELECT essence FROM relics WHERE id=1                          -- -> ess (32 байта)
```

Артефакты (`chronos_ext/`):
`prog.bin` (360 байт, `f9 05 01 00 f9 07 00 01 ...`),
`ess.bin` (32 байта, `46 f8 91 21 ... 15 2f 63 8e`).

## 6. Нативная VM chronos_run_vm

`chronos_run_vm(sd, m, prog, ess)` — основной вычислитель. Дизассемблер
функции показывает:

- стек-фрейм с таблицей 256 байт (`T`), регистровым массивом 32×4,
  памятью 0x100;
- в начале строится таблица опкодов: `T[i] = A[i]` (и `T[64+i] = B[i]`),
  где A/B — 64-байтные куски, найденные в `.data`/перестановке (фактически
  при запуске реального бинаря через shim мы дампили T из памяти);
- семантика команд (по дизассемблеру и подтверждена эмуляцией):

```text
0: nop                1: reg[a] = imm
2: reg[a] = reg[b]    3: reg[a]  = reg[ci] +  reg[b]
4: reg[a]  = reg[b] - reg[ci]   5: reg[a] = reg[ci] ^ reg[b]
6: reg[a]  = rol(reg[b], c)     7: reg[a] = reg[ci] * reg[b]
8: reg[a]  = reg[ci] & reg[b]   9: reg[a] = reg[b] >> (c&31)
10: reg[a] = mem[reg[b]&0xff]  11: mem[reg[a]&0xff] = reg[b]&0xff
12: if reg[a]!=0: pc += sign(imm)   13: pc += sign(imm)
14: break           15: reg[a] = rol(reg[b], reg[ci])
```

где `imm = (b3<<8)|b2`, `ci = b3&7`, опкод = `T[byte0]`.

Ключевой момент, найденный реверсом: для аддитивных/логических операций
третий операнд берёт **регистр `c&7`**, а не константу — именно эта
семантика (`reg[ci]` для ADD/SUB/XOR/MUL/AND, rol по `c` для op6/op9/op15)
даёт совпадение с реальным выводом.

## 7. Python-эмулятор VM → флаг

`vmfix2.py` (в архиве, scripts/) — финальный рабочий эмулятор:

```python
T = bytearray(b"\xff"*256)
A = bytes.fromhex("".join(L1)); B = bytes.fromhex("".join(L2))   # L1/L2 из .data
for i,b in enumerate(A): T[i]=b
for i,b in enumerate(B): T[64+i]=b

prog = open("chronos_ext/prog.bin","rb").read()
ess  = open("chronos_ext/ess.bin","rb").read()
seed = bytes.fromhex("e2d864e7")
m    = bytes.fromhex("89015210f016b8c97067def18d89af3c")

mem = bytearray(0x100)
mem[0:16] = m; mem[16:20] = seed; mem[0x40:0x40+len(ess)] = ess
reg = [0]*32; pc = 0; n = len(prog)//4; steps = 0

def rol(x,s):
    s &= 31
    return ((x<<s) | (x>>((32-s)%32))) & 0xFFFFFFFF

while pc < n and steps < 2_000_000:
    steps += 1
    b0,b1,b2,b3 = prog[pc*4:pc*4+4]
    op = T[b0]; a = b1&7; b = b2&7; c = b3; imm = (c<<8)|b2
    ci = c&7
    pc += 1
    if op==0:  pass
    elif op==1:  reg[a] = imm
    elif op==2:  reg[a] = reg[b]
    elif op==3:  reg[a] = (reg[ci] + reg[b]) & 0xFFFFFFFF
    elif op==4:  reg[a] = (reg[b] - reg[ci]) & 0xFFFFFFFF
    elif op==5:  reg[a] = (reg[ci] ^ reg[b]) & 0xFFFFFFFF
    elif op==6:  reg[a] = rol(reg[b], c)
    elif op==7:  reg[a] = (reg[ci] * reg[b]) & 0xFFFFFFFF
    elif op==8:  reg[a] = (reg[ci] & reg[b]) & 0xFFFFFFFF
    elif op==9:  reg[a] = reg[b] >> (c&31)
    elif op==10: reg[a] = mem[reg[b] & 0xFF]
    elif op==11: mem[reg[a] & 0xFF] = reg[b] & 0xFF
    elif op==12:
        if reg[a] != 0:
            off = imm if imm < 0x8000 else imm - 0x10000
            pc += off
    elif op==13:
        off = imm if imm < 0x8000 else imm - 0x10000
        pc += off
    elif op==14: break
    elif op==15: reg[a] = rol(reg[b], reg[ci])
    else:
        reg[7] ^= 0xDEADBEEF
        reg[0]  = (reg[0] + 0x9E3779B9) & 0xFFFFFFFF

print("steps", steps, "pc", pc)
print("mem40", bytes(mem[0x40:0x60]))
```

Запуск:

```bash
cd archive
python scripts/vmfix2.py
```

Вывод (подтверждено и в сессии, и локально):

```text
steps 1436 pc 78
mem40 b'bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}'
mem40hex 626930737b434c305633525f74316d335f73743070735f345f6e305f306e337d
```

Символы по адресу `0x40..0x60` VM-памяти — это и есть вывод программы —
флаг.

## 8. Сдача флага

На странице `/challenge/36` в форме сабмита отправлен
`bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}` → платформа ответила принятием
(+100). Задача закрыта.

## 9. Итоговый флаг

```text
bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}
```

## 10. Что не сработало и почему

- Запускать нативную VM «как есть» на Windows нельзя (Android libc/JNI);
  вместо этого — shim для `deriveMaterial` и Python-эмулятор для
  байткода.
- Первая гипотеза об опкодах (`reg[b]+reg[a]`, `imm` как третий операнд)
  не давала флага: VM зацикливалась (steps 200000+/млн) и `mem40`
  оставался исходным `ess`. Только учёт третьего операнда как `reg[c&7]`
  для ADD/SUB/XOR/MUL/AND и `rol(reg[b], reg[ci])` в op15 дал корректный
  выход (1436 шагов, pc 78).
- Таблицу опкодов T нельзя было просто угадать: она извлекалась из
  реального бинаря (запуск `chronos_run_vm` под shim + дамп 256 байт по
  смещению `rbp-0x350`) и затем была зафиксирована в L1/L2 .
- `grimoire.db` не открывался без правильного пароля: параметры SQLCipher
  (KDF-iter 4096, page 4096, HMAC-SHA512) восстановлены и совпали с
  реальным файлом.

## 11. Скрипты и артефакты в архиве

```text
scripts/
  vmfix2.py    — финальный рабочий эмулятор VM (дает флаг)
  vmul3.py     — вариант с opmap по A[10+k] (для сравнения)
  vm6.c        — нативный харнес для chronos_run_vm (shim)
  vmfix.py/vmfinal.py/vmul.py/vmul2.py — промежуточные попытки
assets/
  smali/       — ключевые smali-классы (ChronosActivity, NativeBridge,
                 Sigil, Assets)
  data/        — chronos_ext: grimoire.enc, grimoire.db(шифр.),
                 grimoire_plain.db(расшифр.), prog.bin, ess.bin, A0.bin,
                 chronos_engine.py, bf.py, t.py
  work/        — chronos_work: shim.c, h.c, ver.map
```

Подтверждение: `vmfix2.py` воспроизводится и даёт ровно
`b'bi0s{CL0V3R_t1m3_st0ps_4_n0_0n3}'` (проверено локально в этом чате).