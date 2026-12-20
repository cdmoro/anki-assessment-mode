import tempfile
import unittest

from anki_exam_mode.engine import Question, Session
from anki_exam_mode.history import HistoryStore
from anki_exam_mode.pending import PendingSession, PendingStore
from anki_exam_mode.settings import DEFAULT_RULES


class PendingTests(unittest.TestCase):
    def test_restore_and_replace_only_matching_deck_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PendingStore(directory)
            session = Session([
                Question(7, '<b>Q</b>', ('B',), ('B', 'A'), (0,), 'Explanation', 'Source'),
                Question(8, 'Open', ('Answer',)),
            ], 2, random_order=False)
            rules = {**DEFAULT_RULES, 'minutes': 5}
            exam = PendingSession.new(1, 'exam', rules, session)
            practice = PendingSession.new(1, 'practice', rules, session)
            other = PendingSession.new(2, 'exam', rules, session)
            state = {'index': 1, 'responses': {0: (0,)}, 'open_draft': 'typing', 'elapsed': 32.5,
                     'open_responses': {}, 'revealed': [], 'choice_drafts': {}, 'reviewing': False}
            for pending in (exam, practice, other):
                store.begin(pending, state)
            loaded = PendingStore(directory).sessions(1)['exam']
            self.assertEqual(loaded.restore().questions, session.questions)
            self.assertEqual(loaded.restore().responses, {0: (0,)})
            self.assertEqual(loaded.state['open_draft'], 'typing')
            self.assertEqual(loaded.remaining, 267.5)
            self.assertEqual(loaded.answered, 1)
            replacement = PendingSession.new(1, 'exam', rules, session)
            self.assertEqual(store.sessions(1)['exam'].token, exam.token)
            store.begin(replacement, {})
            self.assertEqual(store.sessions(1)['exam'].token, replacement.token)
            self.assertEqual(store.sessions(1)['practice'].token, practice.token)
            self.assertEqual(store.sessions(2)['exam'].token, other.token)
            with self.assertRaises(ValueError):
                store.save(exam, state)
            store.discard(exam.token)
            self.assertEqual(store.sessions(1)['exam'].token, replacement.token)
            store.discard(replacement.token)
            self.assertEqual(set(store.sessions(1)), {'practice'})
            self.assertEqual(HistoryStore(directory).attempts(1), [])

    def test_replacement_protects_meaningful_progress_not_empty_sessions(self):
        session = Session([Question(7, 'Q', ('A',))], 1)
        for mode in ('practice', 'exam'):
            pending = PendingSession.new(1, mode, DEFAULT_RULES, session)
            for state in ({}, {'index': 3, 'elapsed': 45},
                          {'open_draft': '  ', 'practice_drafts': {'0': ''},
                           'choice_drafts': {'0': []}, 'hint_levels': {'0': 0}}):
                with self.subTest(mode=mode, state=state):
                    pending.state = state
                    self.assertFalse(pending.has_progress)
            for state in ({'responses': {'0': False}}, {'open_responses': {'0': ''}},
                          {'open_draft': 'draft'}, {'practice_drafts': {'0': 'draft'}},
                          {'choice_drafts': {'0': [0]}}, {'revealed': [0]},
                          {'hint_levels': {'0': 1}}, {'reviewing': True},
                          {'review_grades': {'0': False}}):
                with self.subTest(mode=mode, state=state):
                    pending.state = state
                    self.assertTrue(pending.has_progress)

    def test_completion_is_atomic_and_cannot_be_recorded_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            session = Session([Question(7, 'Q', ('A',))], 1)
            state = {'responses': {0: True}}
            store = PendingStore(directory)
            history = HistoryStore(directory)
            pending = PendingSession.new(1, 'exam', DEFAULT_RULES, session)
            store.begin(pending, state)
            history.record(1, 'Deck', 'exam', pending.restore(), 42, DEFAULT_RULES,
                           pending_token=pending.token)
            self.assertEqual(store.sessions(1), {})
            self.assertEqual(history.attempts(1)[0].correct, 1)
            with self.assertRaises(ValueError):
                history.record(1, 'Deck', 'exam', pending.restore(), 42, DEFAULT_RULES,
                               pending_token=pending.token)
            self.assertEqual(len(history.attempts(1)), 1)
