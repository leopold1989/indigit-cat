"""Check the published RD72 analytical fixture bytes in the current checkout."""

from hashlib import sha256
from pathlib import Path
import unittest


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "rd72"
PUBLISHED_SHA256 = {
    "boundaries.csv": "e077d7540336ff59bb1341a305bb3c5d07ab36c40d328b34f463aa7d5ef130c8",
    "reference.csv": "6f2d77945e77061666067b7cb300a26e96735904df2acd134adbd76d588bae21",
    "savings.csv": "b3d326eb8a560e0b9398a8a59dbd019c38ed85518509a9349c076f74e3467048",
}


class Rd72FixtureBytesTests(unittest.TestCase):
    def test_checkout_preserves_published_csv_bytes(self):
        for name, expected in PUBLISHED_SHA256.items():
            with self.subTest(fixture=name):
                actual = sha256((FIXTURES / name).read_bytes()).hexdigest()
                self.assertEqual(actual, expected)
