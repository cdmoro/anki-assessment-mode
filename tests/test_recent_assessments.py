from datetime import datetime, timezone
import tempfile
import unittest

from anki_exam_mode.engine import Question, Session
from anki_exam_mode.history import HistoryStore
from anki_exam_mode.recent_assessments import (
    HISTORY_COMMAND, NEW_COMMAND, RETRY_PREFIX, attempt_card, render_recent_assessments,
)


class RecentAssessmentTests(unittest.TestCase):
    def test_cards_use_shared_summary_escape_names_and_limit_to_five(self):
        with tempfile.TemporaryDirectory() as profile:
            store = HistoryStore(profile)
            session = Session([Question(1, 'Q', ('A',))], 1)
            session.responses[0] = True
            for i in range(7):
                store.record(i + 1, 'Old deck', 'practice', session, 30, {},
                             completed_at=datetime(2026, 1, i + 1, tzinfo=timezone.utc))
            recent = store.recent_attempts(7)
            markup = render_recent_assessments(recent, {7: 'Parent::"<script>&', 6: 'Renamed'})
            self.assertEqual(markup.count('<article '), 5)
            self.assertLess(markup.index(f'{RETRY_PREFIX}7'), markup.index(f'{RETRY_PREFIX}6'))
            self.assertNotIn('<script>', markup)
            self.assertIn('&lt;script&gt;&amp;', markup)
            self.assertIn('Renamed', markup)
            self.assertIn('Old deck (deleted)', markup)
            self.assertEqual(markup.count('disabled title="This deck no longer exists"'), 3)
            self.assertIn(HISTORY_COMMAND, markup)
            self.assertIn(NEW_COMMAND, markup)
            card = attempt_card(recent[0], 'Deck')
            self.assertEqual((card.mode, card.score, card.result), ('Practice', '100.0%', 'Passed'))

    def test_empty_state(self):
        markup = render_recent_assessments([], {})
        self.assertIn('No completed assessments yet.', markup)
        self.assertIn(NEW_COMMAND, markup)
        self.assertNotIn('<article ', markup)

    def test_retry_restores_historical_parameters_and_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as profile:
            store = HistoryStore(profile)
            session = Session([Question(1, 'Q', ('A',))], 1, pass_mark=1, pass_mark_unit='answers', recall=True)
            rules = {'count': 24, 'minutes': 15, 'question_order': 'custom_field', 'order_field': 'Number',
                     'order_direction': 'desc', 'shuffle_options': False, 'require_all': True,
                     'open_mode': 'free', 'hints': 'always'}
            id_ = store.record(99, 'Deck', 'exam', session, 45, rules)
            attempt = store.attempt(id_)
            restored = attempt.retry_rules()
            for key, value in rules.items():
                self.assertEqual(restored[key], value)
            self.assertEqual(restored['mark'], 1)
            self.assertEqual(restored['mark_unit'], 'answers')
            self.assertTrue(restored['recall'])
            self.assertNotIn('hint_usage', restored)
            old_id = store.record(99, 'Deck', 'practice', session, 45, {'random_order': False})
            old_rules = store.attempt(old_id).retry_rules()
            self.assertEqual(old_rules['count'], 1)
            self.assertEqual(old_rules['question_order'], 'oldest_added')
            self.assertIsNone(store.attempt(10000))
