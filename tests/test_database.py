import tempfile
import unittest
import gc
from pathlib import Path

import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        database.DB_PATH = Path(self.tempdir.name) / "test.db"
        database.init_db()

    def tearDown(self):
        gc.collect()
        self.tempdir.cleanup()

    def test_referral_awards_2500_once(self):
        database.get_or_create_user(1, "referrer", "Referrer")
        database.get_or_create_user(2, "invitee", "Invitee", referrer_id=1)
        database.get_or_create_user(2, "invitee", "Invitee", referrer_id=1)

        user = database.get_user(1)
        invitee = database.get_user(2)
        self.assertEqual(user["coins"], 2500)
        self.assertEqual(user["refs"], 1)
        self.assertEqual(invitee["referrer_id"], 1)

    def test_tap_and_upgrade_levels(self):
        database.get_or_create_user(10, "player", "Player")
        success, user = database.tap_user(10, 1)
        self.assertTrue(success)
        self.assertEqual(user["coins"], 1)

        success, _, user = database.upgrade_taps(10)
        self.assertFalse(success)
        self.assertEqual(user["tap_level"], 1)

    def test_withdrawal_minimum_and_balance(self):
        database.get_or_create_user(20, "player", "Player")
        success, _, _ = database.create_withdrawal(20, 99999)
        self.assertFalse(success)


if __name__ == "__main__":
    unittest.main()
