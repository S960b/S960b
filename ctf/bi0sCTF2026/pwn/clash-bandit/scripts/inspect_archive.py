#!/usr/bin/env python3
"""Inspect a local ZIP without extracting or executing any member."""
import argparse
import ast
import hashlib
import zipfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive')
    args = p.parse_args()
    count = checked = failed = 0
    with zipfile.ZipFile(args.archive) as z:
        bad = z.testzip()
        if bad is not None:
            raise SystemExit('CRC failure: ' + bad)
        print('ZIP CRC: OK')
        for entry in sorted(z.infolist(), key=lambda e: e.filename):
            if entry.is_dir():
                continue
            data = z.read(entry)
            name = entry.filename.replace('\\', '/')
            print(f'{name} | {len(data)} bytes | {hashlib.sha256(data).hexdigest()}')
            count += 1
            if name.endswith('.py'):
                checked += 1
                try:
                    ast.parse(data, filename=name)
                except SyntaxError as exc:
                    failed += 1
                    print(f'  Python syntax: FAIL (line {exc.lineno})')
                else:
                    print('  Python syntax: OK')
    print(f'Files: {count}; Python syntax: {checked-failed}/{checked}')
    return bool(failed)


if __name__ == '__main__':
    raise SystemExit(main())
