from mysql.connector import DatabaseError

from test_parts_6_7 import MySQLTests


class RecordIntegrityTests(MySQLTests):
    def assert_rejected(self, sql, params, errno):
        with self.assertRaises(DatabaseError) as error:
            self.query(sql, params)
        self.assertEqual(error.exception.errno, errno)
        self.db.rollback()

    def test_movie_requires_description_and_has_distinct_genres(self):
        for value, errno in ((None, 1048), (" \t ", 3819)):
            with self.subTest(value=value):
                self.assert_rejected("UPDATE Movies SET description = %s WHERE movie_id = 1",
                                     (value,), errno)

        genres = "SELECT genre FROM Movie_Genres WHERE movie_id = 1 ORDER BY genre"
        self.assertEqual(self.query(genres), [("Science Fiction",), ("Thriller",)])
        self.assert_rejected("INSERT INTO Movie_Genres VALUES (1, %s)", ("Thriller",), 1062)
        self.assert_rejected("INSERT INTO Movie_Genres VALUES (1, %s)", (" \t ",), 3819)
        self.query("DELETE FROM Movie_Genres WHERE movie_id = 1 AND genre = 'Science Fiction'")
        self.assertEqual(self.query(genres), [("Thriller",)])

    def test_purchase_method_is_optional_and_belongs_to_client(self):
        update = "UPDATE Ticket_Purchase SET p_method_id = %s WHERE purchase_id = 1"
        for method_id in (3, 99999):
            with self.subTest(method_id=method_id):
                self.assert_rejected(update, (method_id,), 1452)
        self.assertEqual(self.query(update, (None,)), 1)
        self.assertEqual(self.query(update, (2,)), 1)
