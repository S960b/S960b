"""Offline regression tests against the extracted original APK components."""

import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from solve_blinds import (  # noqa: E402
    dex_tables, java_hook_forward, java_hook_inverse,
    java_decoy_forward, java_decoy_inverse,
    native_forward, native_inverse, read_native_tables, solve,
)

ASSETS = HERE.parent / "assets"


class BlindsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dex = (ASSETS / "classes3.dex").read_bytes()
        cls.lib = (ASSETS / "libblinds.so").read_bytes()

    def test_java_hook(self):
        mask, raw = dex_tables(self.dex)
        plain = java_hook_inverse(raw, mask)
        self.assertEqual(java_hook_forward(plain, mask), raw)
        self.assertEqual(plain[:10], b"\x00" * 10)
        self.assertEqual(plain[10:15], b"bi0s{")

    def test_java_decoy(self):
        _, raw = dex_tables(self.dex)
        plain = java_decoy_inverse(raw)
        self.assertEqual(java_decoy_forward(plain), raw)
        self.assertFalse(plain.startswith(b"bi0s{"))

    def test_native_hook(self):
        _, rand, random, expected, decoy = read_native_tables(self.lib)
        plain = native_inverse(expected, rand, random)
        self.assertEqual(native_forward(plain, rand, random), expected)
        self.assertNotEqual(decoy, expected)
        self.assertTrue(plain.rstrip(b"\0").endswith(b"}"))

    def test_candidate_digest(self):
        flag = solve(self.dex, self.lib)["candidate"]
        self.assertEqual(hashlib.sha256(flag).hexdigest(),
                         "c3b76ef24eb52d84073cfb518d37a914e60214bac59e3f1c983110f42d7f6cb7")


if __name__ == "__main__":
    unittest.main()
