"""Tests for the booking rules. Run them with: python -m unittest -v"""
import os
import sqlite3
import tempfile
import threading
import unittest

import db
from app import app

app.config['TESTING'] = True
app.config['WTF_CSRF_ENABLED'] = False     # the tests send forms without opening the page first

ANNA, BRUNO = 1, 2


class BookingTests(unittest.TestCase):

    def setUp(self):
        """Each test gets its own small database, so the real one is never touched."""
        real = sqlite3.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database.db'))
        tables = real.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()
        real.close()

        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, 'test.db')
        self.old_connection = db.get_db_connection
        db.get_db_connection = self.connect

        conn = self.connect()
        for (sql,) in tables:
            conn.execute(sql)
        conn.executescript('''
            INSERT INTO users (UId, username, password_hash, role) VALUES
                (1, 'anna', 'x', 'Adventurer'), (2, 'bruno', 'x', 'Adventurer'), (3, 'pablo', 'x', 'Adventurer');
            INSERT INTO quests (QId, title, duration, quest_type, difficulty) VALUES (1, 'Test quest', 120, 'Magic', 'Easy');
            INSERT INTO sessions (SId, QId, day, start_time, location) VALUES
                (1, 1, 'Monday',   '15:00', 'Tower'),    -- 4 hours from now: too late to change
                (2, 1, 'Thursday', '10:00', 'Tower'),
                (3, 1, 'Thursday', '11:00', 'Forest'),   -- overlaps with session 2
                (4, 1, 'Friday',   '10:00', 'Tower');
        ''')
        conn.commit()
        conn.close()

    def tearDown(self):
        db.get_db_connection = self.old_connection
        self.folder.cleanup()

    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def logged_in(self, user_id):
        client = app.test_client()
        with client.session_transaction() as session:
            session['_user_id'] = str(user_id)
            session['_fresh'] = True
        return client

    def book(self, user_id, session_id, role='Mage', places=1):
        return self.logged_in(user_id).post(
            f'/session/{session_id}', data={'party_role': role, 'places_reserved': places})

    def places(self, user_id):
        return sum(row['places_reserved'] for row in db.get_adventurer_schedule(user_id))

    def test_booking_is_saved(self):
        self.book(ANNA, 2, 'Mage', 2)
        self.assertEqual(self.places(ANNA), 2)
        self.assertEqual(db.get_role_availability(2)['Mage'], 1)

    def test_full_role_is_refused(self):
        self.book(ANNA, 2, 'Healer', 2)
        self.book(BRUNO, 2, 'Healer', 1)
        self.assertEqual(self.places(BRUNO), 0)

    def test_more_than_three_places_a_week_is_refused(self):
        self.book(ANNA, 2, places=2)
        self.book(ANNA, 4, places=2)
        self.assertEqual(self.places(ANNA), 2)

    def test_overlapping_session_is_refused(self):
        self.book(ANNA, 2)
        self.book(ANNA, 3)
        self.assertEqual(self.places(ANNA), 1)

    def test_cancel_only_more_than_8_hours_before(self):
        self.book(ANNA, 1)     # Monday 15:00, and "now" is Monday 11:00
        self.book(ANNA, 2)
        for booking in db.get_user_participations(ANNA):
            self.logged_in(ANNA).post(f"/profile/cancel/{booking['participation_id']}")
        left = [row['session_id'] for row in db.get_user_participations(ANNA)]
        self.assertEqual(left, [1])

    def test_changing_a_booking_respects_capacity(self):
        self.book(ANNA, 2, 'Healer', 2)
        self.book(BRUNO, 2, 'Mage', 1)
        booking = db.get_user_participations(BRUNO)[0]['participation_id']
        for role in ('Healer', 'Warrior'):      # Healer is full, Warrior is free
            self.logged_in(BRUNO).post(f'/profile/modify/{booking}', data={'party_role': role, 'places_reserved': 2})
            expected = 'Mage' if role == 'Healer' else 'Warrior'
            self.assertEqual(db.get_user_participations(BRUNO)[0]['party_role'], expected)

    def test_two_people_cannot_take_the_same_last_places(self):
        """Both users see 2 free places, then both try to save at the same moment."""
        results = []
        start = threading.Barrier(2)

        def save(user_id):
            start.wait()
            results.append(db.join_session(2, user_id, 'Healer', 2))

        threads = [threading.Thread(target=save, args=(user,)) for user in (ANNA, BRUNO)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(db.get_role_availability(2)['Healer'], 0)

    def test_text_instead_of_a_number_does_not_crash(self):
        self.assertEqual(app.test_client().get('/?warrior_places=abc').status_code, 200)
        self.assertEqual(self.book(ANNA, 2, places='abc').status_code, 302)
        self.assertEqual(self.places(ANNA), 0)

    def test_shared_test_accounts_cannot_be_edited(self):
        self.logged_in(3).post('/profile/edit', data={'update_type': 'username', 'username': 'hacked'})
        self.assertEqual(db.get_user_by_id(3).username, 'pablo')


if __name__ == '__main__':
    unittest.main()
