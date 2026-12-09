#!/usr/bin/env python3
"""Verify the documented Setup facts in the supplied local Solidity file."""
import argparse
import re
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', nargs='?', type=Path,
                   default=Path(__file__).resolve().parents[1] / 'assets/src/Setup.sol')
    args = p.parse_args()
    src = args.source.read_text(encoding='utf-8')
    src = re.sub(r'/\*.*?\*/|//[^\n]*', '', src, flags=re.S)
    checks = {
        'initial funding: 100 ether': r'INITIAL_FUNDING\s*=\s*100\s+ether',
        'creates Treasury': r'new\s+Treasury\s*\(',
        'creates ExecutionModule': r'new\s+ExecutionModule\s*\(',
        'funds treasury': r'address\s*\(treasury\)\.call\s*\{\s*value\s*:\s*INITIAL_FUNDING\s*\}',
        'records configuration': r'treasury\.setPermissionConfig\s*\(',
        'transfers ownership': r'treasury\.transferOwnership\s*\(msg\.sender\)',
        'strict balance threshold': r'return\s+player\.balance\s*>\s*100\s+ether\s*;',
    }
    results = [(label, bool(re.search(pattern, src))) for label, pattern in checks.items()]
    results.append(('no applyPermissionConfig call in Setup',
                    not bool(re.search(r'\.applyPermissionConfig\s*\(', src))))
    for label, ok in results:
        print(f'{"OK" if ok else "FAIL"}: {label}')
    print(f'{sum(ok for _, ok in results)}/{len(results)} source checks passed')
    return not all(ok for _, ok in results)


if __name__ == '__main__':
    raise SystemExit(main())
