import unittest

from gvsd.errors import CODES, GvsdError, Refused


class ErrorsTest(unittest.TestCase):
    def test_code_and_message(self):
        error = GvsdError("locked", "busy")
        self.assertEqual((error.code, error.message, str(error)), ("locked", "busy", "busy"))

    def test_the_spec_codes(self):
        self.assertEqual(CODES, {"no_data_repo", "no_remote", "not_a_data_repo", "public_repo", "privacy_unknown",
                                 "network", "push_rejected", "locked", "bad_write", "git",
                                 "usage", "internal", "unknown_repo", "unknown_message", "ambiguous_id",
                                 "not_allowed", "not_pushed", "not_in_repo", "duplicate", "conflict", "not_permitted", "no_email", "unknown_member", "missing_piece",
                                 "not_available", "checksum", "exists", "unsafe_path",
                                 "not_owner", "no_consumers", "wrong_schema",
                                 "missing_response", "objection_open", "still_declared"})

    def test_unknown_code_is_a_programming_error(self):
        with self.assertRaisesRegex(ValueError, "unknown error code"):
            GvsdError("oops", "x")

    def test_refused_has_its_own_code(self):
        error = Refused("short_id_taken", "taken")
        self.assertIsInstance(error, GvsdError)
        self.assertEqual(error.code, "short_id_taken")


if __name__ == "__main__":
    unittest.main()
