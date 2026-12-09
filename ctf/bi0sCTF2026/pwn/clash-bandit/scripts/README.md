# Scripts / Скрипты

Working local review utilities (Python 3, standard library only):

- [inspect_archive.py](inspect_archive.py): CRC, file sizes, SHA-256 and Python syntax in the original ZIP, without executing archived code.
- [check_setup.py](check_setup.py): eight textual checks of the documented Setup facts.

Обе утилиты проверены локально. Первая требует оригинальный ZIP, вторая работает с исходником Setup в репозитории. Это инструменты проверки, не солверы.

The original archive contains five different scripts: check.py, conn.py, exploit.py, getflag.py, probe_rpc.py. They are not copied into this edition because the original tooling includes operational fund-transfer and instance automation. The original files have not been replaced by these utilities in the archive.
