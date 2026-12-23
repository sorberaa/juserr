import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        database.DB_PATH = Path(self.tempdir.name) / "test.db"
        database.init_db()

    def tearDown(self):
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

        with database.connect() as db:
            db.execute("UPDATE users SET coins = 10000 WHERE user_id = ?", (10,))
        success, _, user = database.upgrade_taps(10)
        self.assertTrue(success)
        self.assertEqual(user["tap_level"], 2)

        success, user = database.tap_user(10, 2)
        self.assertTrue(success)
        self.assertEqual(user["energy"], 2998)
        self.assertEqual(user["total_taps"], 2)

    def test_upgraded_tap_only_requires_one_energy_point(self):
        database.get_or_create_user(11, "player", "Player")
        with database.connect() as db:
            db.execute(
                "UPDATE users SET tap_level = 2, energy = 1, energy_updated_at = ? "
                "WHERE user_id = ?",
                ((datetime.now() + timedelta(seconds=5)).isoformat(timespec="seconds"), 11),
            )

        success, user = database.tap_user(11, 2)

        self.assertTrue(success)
        self.assertEqual(user["coins"], 2)
        self.assertEqual(user["energy"], 0)

    def test_withdrawal_minimum_and_balance(self):
        database.get_or_create_user(20, "player", "Player")
        success, _, _ = database.create_withdrawal(20, 99999)
        self.assertFalse(success)

    def test_energy_regenerates_one_point_per_second(self):
        database.get_or_create_user(30, "player", "Player")
        with database.connect() as db:
            db.execute(
                "UPDATE users SET energy = 100, energy_updated_at = ? WHERE user_id = ?",
                ((datetime.now() - timedelta(seconds=5)).isoformat(), 30),
            )

        user = database.get_user(30)
        self.assertGreaterEqual(user["energy"], 104)
        self.assertLessEqual(user["energy"], 105)


if __name__ == "__main__":
    unittest.main()
