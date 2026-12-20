import re
import unittest

from gvsd import ids


class IdsTest(unittest.TestCase):
    def test_length_and_alphabet(self):
        u = ids.new_ulid()
        self.assertEqual(len(u), 26)
        self.assertRegex(u, r"^[0-9A-HJKMNP-TV-Z]{26}$")

    def test_ordering(self):
        a, b = ids.new_ulid(1_000), ids.new_ulid(1_001)
        self.assertLess(a, b)
        self.assertLess(ids.new_ulid(0), ids.new_ulid(1 << 47))

    def test_time_round_trip(self):
        for ms in (0, 1, 1_764_948_727_123, (1 << 48) - 1):
            self.assertEqual(ids.ulid_time_ms(ids.new_ulid(ms)), ms)

    def test_random_part_differs(self):
        self.assertNotEqual(ids.new_ulid(5), ids.new_ulid(5))

    def test_out_of_range(self):
        with self.assertRaisesRegex(ValueError, "48 bits"):
            ids.new_ulid(1 << 48)
        with self.assertRaisesRegex(ValueError, "not a ULID"):
            ids.ulid_time_ms("short")

    def test_short_id(self):
        u = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
        self.assertEqual(ids.short_id("request", u), "P-9g5fav")
        self.assertEqual(ids.short_id("notice", u), "A-" + u[-6:].lower())
        self.assertEqual(ids.short_id("announcement", u), "N-" + u[-6:].lower())
        self.assertEqual(ids.short_id("change", u), "C-" + u[-6:].lower())
        self.assertEqual(ids.short_id("proposal", u), "R-" + u[-6:].lower())
        with self.assertRaisesRegex(ValueError, "unknown channel"):
            ids.short_id("other", u)

    def test_instant_out_of_range(self):
        for ms in (-1, 253402300800000):
            with self.assertRaisesRegex(ValueError, "instant out of range"):
                ids.format_instant(ms)
        self.assertTrue(ids.format_instant(253402300799999).startswith("9999-12-31T23:59:59.999"))

    def test_instant(self):
        self.assertEqual(ids.format_instant(1_764_948_727_123), "2025-12-05T15:32:07.123Z")
        self.assertEqual(ids.format_instant(5), "1970-01-01T00:00:00.005Z")
        self.assertRegex(ids.now_instant(), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


if __name__ == "__main__":
    unittest.main()
