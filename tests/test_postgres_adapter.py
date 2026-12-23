import unittest

from database import PostgresConnection, postgres_schema


class FakeCursor:
    def __init__(self):
        self.statement = None
        self.parameters = None

    def execute(self, statement, parameters):
        self.statement = statement
        self.parameters = parameters

    def fetchone(self):
        return {"id": 73}

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.committed = False
        self.closed = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        raise AssertionError("Unexpected rollback")

    def close(self):
        self.closed = True


class PostgresAdapterTests(unittest.TestCase):
    def test_sqlite_insert_is_converted_to_postgres_and_returns_id(self):
        raw_connection = FakeConnection()
        connection = PostgresConnection(raw_connection)

        with connection as db:
            cursor = db.execute(
                "INSERT INTO shops (name) VALUES (?)",
                ("Example",),
            )
            self.assertEqual(cursor.lastrowid, 73)

        self.assertEqual(
            raw_connection.fake_cursor.statement,
            "INSERT INTO shops (name) VALUES (%s) RETURNING id",
        )
        self.assertEqual(raw_connection.fake_cursor.parameters, ("Example",))
        self.assertTrue(raw_connection.committed)
        self.assertTrue(raw_connection.closed)

    def test_non_id_insert_does_not_get_returning_clause(self):
        raw_connection = FakeConnection()
        connection = PostgresConnection(raw_connection)

        connection.execute(
            "INSERT INTO shop_likes (user_id, shop_id) VALUES (?, ?)",
            (7, 9),
        )

        self.assertEqual(
            raw_connection.fake_cursor.statement,
            "INSERT INTO shop_likes (user_id, shop_id) VALUES (%s, %s)",
        )

    def test_postgres_schema_replaces_sqlite_column_types(self):
        schema = """
            CREATE TABLE sample (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """

        postgres = postgres_schema(schema)
        self.assertIn("id BIGSERIAL PRIMARY KEY", postgres)
        self.assertIn("user_id BIGINT NOT NULL", postgres)
        self.assertIn("created_at TEXT NOT NULL DEFAULT ''", postgres)
        self.assertNotIn("AUTOINCREMENT", postgres)


if __name__ == "__main__":
    unittest.main()
