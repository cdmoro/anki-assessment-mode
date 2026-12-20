import tempfile
import unittest
from datetime import datetime, timezone

from anki_exam_mode.engine import Question, Session
from anki_exam_mode.history import HistoryStore, history_deck_scopes


class HistoryTests(unittest.TestCase):
    def session(self, mark=75, unit='percent'):
        question = Question(1, 'Question', ('Answer',))
        session = Session([question] * 4, 4, mark, False, pass_mark_unit=unit)
        session.responses = {0: True, 1: True, 2: True, 3: False}
        return session

    def test_persistence_filtering_and_snapshots(self):
        with tempfile.TemporaryDirectory() as profile, tempfile.TemporaryDirectory() as other:
            store = HistoryStore(profile)
            first = datetime(2026, 1, 2, tzinfo=timezone.utc)
            second = datetime(2026, 1, 3, tzinfo=timezone.utc)
            rules = {'count': 24, 'minutes': 10, 'question_order': 'random', 'shuffle_options': True}
            record_id = store.record(10, 'Deck', 'exam', self.session(), 120, rules, completed_at=first)
            rules['minutes'] = 5
            store.record(10, 'Renamed Deck', 'practice', self.session(4, 'answers'), 80, rules, completed_at=second)
            store.record(20, 'Another', 'exam', self.session(), 60, rules, completed_at=second)
            store = HistoryStore(profile)
            first_attempt, second_attempt = store.attempts(10)
            self.assertEqual(first_attempt.id, record_id)
            self.assertEqual(first_attempt.rules['minutes'], 10)
            self.assertEqual(first_attempt.rules['count'], 24)
            self.assertEqual(first_attempt.total, 4)
            self.assertEqual(first_attempt.score, 75)
            self.assertTrue(first_attempt.passed)
            self.assertEqual(first_attempt.pass_label, '75%')
            self.assertEqual(first_attempt.elapsed, 120)
            self.assertFalse(second_attempt.passed)
            self.assertEqual(second_attempt.pass_label, '4/4')
            self.assertEqual(second_attempt.pass_percentage, 100)
            self.assertEqual(store.attempts(10, 'exam'), [first_attempt])
            self.assertEqual(store.attempts(10, 'practice'), [second_attempt])
            self.assertEqual(store.decks(), {20: 'Another', 10: 'Renamed Deck'})
            self.assertEqual(store.deck_counts(), {10: 2, 20: 1})
            self.assertEqual(store.deck_mode_counts(), {10: {'exam': 1, 'practice': 1}, 20: {'exam': 1}})
            self.assertEqual(len(store.attempts(20)), 1)
            self.assertEqual(HistoryStore(other).attempts(10), [])

    def test_unanswered_and_repeated_attempts(self):
        with tempfile.TemporaryDirectory() as profile:
            store = HistoryStore(profile)
            session = self.session(3, 'answers')
            session.responses.pop(3)
            time = datetime(2026, 1, 3, tzinfo=timezone.utc)
            store.record(1, 'Deck', 'exam', session, 600, {}, completed_at=time)
            session.responses.clear()
            store.record(1, 'Deck', 'exam', session, 10, {}, completed_at=time)
            attempts = store.attempts(1)
            self.assertEqual([a.correct for a in attempts], [3, 0])
            self.assertEqual([a.unanswered for a in attempts], [1, 4])
            self.assertEqual([a.passed for a in attempts], [True, False])
            self.assertNotEqual(attempts[0].id, attempts[1].id)

    def test_recent_attempts_across_decks_and_modes(self):
        with tempfile.TemporaryDirectory() as profile:
            store = HistoryStore(profile)
            self.assertEqual(store.recent_attempts(), [])
            self.assertEqual(store.deck_counts(), {})
            self.assertEqual(store.deck_mode_counts(), {})
            identifiers = []
            for index, day in enumerate((2, 3, 4, 5, 6, 6, 1)):
                identifiers.append(store.record(
                    index % 2 + 1, 'Deck', 'practice' if index % 2 else 'exam',
                    self.session(), 10, {}, completed_at=datetime(2026, 1, day, tzinfo=timezone.utc),
                ))
            self.assertEqual([attempt.id for attempt in store.recent_attempts()], identifiers[1:6][::-1])
            self.assertEqual(store.recent_attempts(2), store.recent_attempts()[:2])
            self.assertEqual(store.deck_counts(), {1: 4, 2: 3})

    def test_parent_scopes_follow_current_hierarchy_and_keep_deleted_history(self):
        current = {
            1: 'UK', 2: 'UK::Exams', 3: 'UK::Exams::Exam 01',
            4: 'UK::Practice', 5: 'UK extra', 6: 'UK::Empty',
            7: 'Other', 8: 'Other::Moved',
        }
        historical = {
            1: 'Old UK', 3: 'Old UK::Exams::Exam 01', 4: 'UK::Practice',
            5: 'UK extra', 8: 'UK::Exams::Moved', 9: 'UK::Exams::Removed',
        }
        counts = {1: 2, 3: 5, 4: 3, 5: 4, 8: 1, 9: 2}
        scopes = history_deck_scopes(current, historical, counts)
        self.assertEqual(set(scopes), {1, 2, 3, 4, 5, 7, 8, 9})
        self.assertEqual(scopes[1].deck_ids, {1, 3, 4, 9})
        self.assertEqual(scopes[1].count, 12)
        self.assertEqual(scopes[2].deck_ids, {3, 9})
        self.assertEqual(scopes[2].count, 7)
        self.assertEqual(scopes[7].deck_ids, {8})
        self.assertEqual(scopes[3].name, current[3])
        self.assertEqual(scopes[9].name, 'UK::Exams::Removed (deleted)')
        self.assertEqual(scopes[5].count, 4)
        self.assertEqual(history_deck_scopes(current, {}, {}), {})

    def test_combined_attempts_merge_by_date_and_filter_mode(self):
        with tempfile.TemporaryDirectory() as profile:
            store = HistoryStore(profile)
            first = store.record(2, 'Parent::Child', 'exam', self.session(), 10, {},
                                 completed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
            last = store.record(1, 'Parent', 'practice', self.session(), 10, {},
                                completed_at=datetime(2026, 1, 3, tzinfo=timezone.utc))
            middle = store.record(3, 'Parent::Child2', 'exam', self.session(), 10, {},
                                  completed_at=datetime(2026, 1, 2, tzinfo=timezone.utc))
            store.record(4, 'Unrelated', 'exam', self.session(), 10, {})
            self.assertEqual([a.id for a in store.attempts_for_decks([1, 2, 3, 3])], [first, middle, last])
            self.assertEqual([a.id for a in store.attempts_for_decks([1, 2, 3], 'exam')], [first, middle])
            self.assertEqual(store.attempts_for_decks([]), [])
