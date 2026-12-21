#!/usr/bin/env python3
"""Recompute the DOS TOKEN prefix from the saved state hashes (pure hashlib check).

Usage:
    python3 scripts/06_verify_token.py
"""
import hashlib

F98 = "c93b6e4100b94473c9fa75ee5cde2bc599e127c68c34f23971d5f03c94066f79"
F97 = "21d80beef55c92f48901a44a45436d0f"
F99_CLR1 = "f1c59f177a3cb08dd99ba4771e42cff73435b01ac892f0060e2b9f6c2dd2b5ad"
F99_S2_EXPECTED = "6be28cc08b9f2cdacd87256b53a2d89691a4cf042c556a58616d0272d95ee54d"
F99_FINAL = "f858a422b5bbe42f873b07a0a1b8cd3bcac36f0bfa5fce136a5e8a70b2ca28d4"


def main():
    f99_s2 = hashlib.sha256(bytes.fromhex(F99_CLR1 + F97)).hexdigest()
    print("F99 after STG2 init :", f99_s2)
    print("expected            :", F99_S2_EXPECTED, "match:", f99_s2 == F99_S2_EXPECTED)
    token_full = hashlib.sha256(bytes.fromhex(F98 + F99_FINAL)).hexdigest()
    print("full token hash     :", token_full)
    print("DOS TOKEN (32 hex)  :", token_full[:32])


if __name__ == "__main__":
    main()
