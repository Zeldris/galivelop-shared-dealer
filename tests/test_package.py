import unittest

import gvsd


class PackageTest(unittest.TestCase):
    def test_version_is_a_string(self):
        self.assertRegex(gvsd.__version__, r"^\d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
