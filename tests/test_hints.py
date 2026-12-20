import tempfile
import unittest

from anki_exam_mode.engine import Question, Session, generated_choices, hint_state
from anki_exam_mode.history import HistoryStore
from anki_exam_mode.mappings import known_mapping
from anki_exam_mode.pending import PendingSession, PendingStore
from anki_exam_mode.settings import normalize_rules


class HintTests(unittest.TestCase):
    def test_progressive_letters_never_reveal_everything(self):
        question = Question(1, 'Who?', ('<b>José García</b>',))
        session = Session([question], 1, allow_hints=True)
        self.assertTrue(session.request_hint(0))
        self.assertEqual(session.hints(0)[1], '____ ______')
        masks = []
        while session.request_hint(0):
            masks.append(session.hints(0)[1])
        self.assertTrue(masks)
        self.assertEqual(masks[-1].count('_'), 1)
        self.assertTrue(all(a.count('_') > b.count('_') for a, b in zip(masks, masks[1:])))
        self.assertEqual(session.hints(0)[1], masks[-1])
        session.responses[0] = True
        self.assertEqual(session.hint_summary()['correct_with_hints'], 1)
        self.assertEqual(session.results()['score'], 100)

    def test_eliminations_keep_correct_and_one_distractor(self):
        q = Question(1, 'Q', ('A', 'B'), ('A','B','C','D','E','F'), (0,1))
        s = Session([q], 1, allow_hints=True)
        self.assertTrue(s.request_hint(0))
        first = set(s.hints(0)[2])
        self.assertEqual(len(first), 2)
        self.assertTrue(s.request_hint(0))
        last = set(s.hints(0)[2])
        self.assertEqual(len(last), 3)
        self.assertTrue(first < last)
        self.assertFalse(last & {0,1})
        self.assertFalse(s.request_hint(0))
        self.assertFalse(hint_state(Question(2, 'Q', ('True',), ('True', 'False'), (0,)), 0)[3])

    def test_custom_hint_and_unsupported_answers(self):
        q = Question(1, 'Q', ('<img src="a.png">',), hint='Look at the shape')
        self.assertEqual(hint_state(q, 0), (False, '', (), True))
        self.assertEqual(hint_state(q, 1), (True, '', (), False))
        for answer in ('[sound:a.mp3]', '<img src="a.png">', 'x', 'X' * 101):
            self.assertFalse(hint_state(Question(1, 'Q', (answer,)), 0)[3])
        self.assertFalse(Session([q], 1).request_hint(0))
        self.assertEqual(known_mapping(['Front', 'Back', 'Hint'])['hint'], 'Hint')

    def test_generated_choices_use_full_bank_and_fallback(self):
        bank = [Question(i, f'Question {i}', (answer,), note_type_id=4)
                for i, answer in enumerate(('London', 'Paris', 'Dublin', 'Rome', 'london', '123'))]
        bank += [Question(7, 'Other', ('Madrid',), note_type_id=5),
                 Question(8, 'Question 0', ('Berlin',), note_type_id=4)]
        s = Session(bank, 1, random_order=False, open_mode='generated')
        question = s.questions[0]
        self.assertEqual(set(question.options), {'London', 'Paris', 'Dublin', 'Rome'})
        self.assertEqual(question.options[question.correct_indices[0]], 'London')
        self.assertTrue(s.grade(0, question.correct_indices))
        self.assertEqual(bank[0].options, ())
        self.assertEqual(generated_choices(bank[0], bank[:3]), bank[0])
        self.assertEqual(Session(bank, 1, random_order=False, open_mode='generated', recall=True).questions[0], bank[0])

    def test_generated_choices_prefer_topic_and_deck(self):
        q = Question(1, 'What is the capital of England?', ('London',),
                     note_type_id=1, deck_id=10, tags=('geography::capitals',))
        related = [
            Question(2, 'What is the capital of Scotland?', ('Edinburgh',), note_type_id=1, deck_id=10, tags=q.tags),
            Question(3, 'What is the capital of France?', ('Paris',), note_type_id=1, deck_id=10, tags=q.tags),
            Question(4, 'What is the capital of Ireland?', ('Dublin',), note_type_id=1, deck_id=10, tags=q.tags),
        ]
        unrelated = [Question(10+i, 'Who wrote this book?', (f'Author {i}',), note_type_id=1,
                              deck_id=20, tags=('literature',)) for i in range(150)]
        # Related entries must remain discoverable despite a large unrelated pool.
        for _ in range(10):
            generated = generated_choices(q, [q, *unrelated, *related])
            self.assertTrue(generated.generated)
            self.assertEqual(set(generated.options), {'London', 'Edinburgh', 'Paris', 'Dublin'})

    def test_generated_choices_distinguish_answer_formats(self):
        q = Question(1, 'When did it happen?', ('1999',), note_type_id=1)
        bank = [q] + [Question(i+2, f'When did event {i} happen?', (a,), note_type_id=1)
                      for i, a in enumerate(('2001', '1989', '1975', '20', '45%', '£50', '1999.0', '2001.'))]
        self.assertEqual(set(generated_choices(q, bank).options), {'1999', '2001', '1989', '1975'})
        binary = Question(100, 'Is it true?', ('TRUE',), note_type_id=1)
        self.assertIs(generated_choices(binary, [binary, *bank]), binary)

    def test_generated_choices_exclude_cosmetic_duplicates_and_other_correct_answers(self):
        q = Question(1, 'Capital?', ('London',), note_type_id=1)
        bank = [q, Question(2, 'Capital?', ('Berlin',), note_type_id=1)]
        bank += [Question(i+3, f'Q {i}', (a,), note_type_id=1)
                 for i, a in enumerate(('London.', ' LONDON ', 'Berlin!', 'Paris', 'Rome', 'Dublin'))]
        self.assertEqual(set(generated_choices(q, bank).options), {'London', 'Paris', 'Rome', 'Dublin'})
        self.assertIs(generated_choices(q, bank[:-1]), q)

    def test_persistence_and_history(self):
        q = Question(1, 'Q', ('London',))
        s = Session([q], 1, allow_hints=True, open_mode='type')
        s.request_hint(0)
        s.request_hint(0)
        with tempfile.TemporaryDirectory() as directory:
            store = PendingStore(directory)
            pending = PendingSession.new(12, 'practice', normalize_rules({}), s)
            store.begin(pending, {'hint_levels': s.hint_levels, 'open_responses': {0: 'London'}})
            saved = store.sessions(12)['practice']
            self.assertEqual(saved.answered, 0)
            restored = saved.restore()
            self.assertTrue(restored.allow_hints)
            self.assertEqual(restored.open_mode, 'type')
            self.assertEqual(restored.hints(0), s.hints(0))
            restored.responses[0] = True
            history = HistoryStore(directory)
            history.record(12, 'Deck', 'practice', restored, 10, {}, pending_token=pending.token)
            self.assertEqual(history.attempts(12)[0].rules['hint_usage'],
                             {'hints_used': 2, 'hinted_questions': 1, 'correct_with_hints': 1})

    def test_rules_defaults_and_validation(self):
        self.assertEqual(normalize_rules({})['hints'], 'practice')
        self.assertEqual(normalize_rules({'open_mode': 'invalid'})['open_mode'], 'auto')
        self.assertEqual(normalize_rules({'hints': 'always', 'open_mode': 'free'})['open_mode'], 'free')
