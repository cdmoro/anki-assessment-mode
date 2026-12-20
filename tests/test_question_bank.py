import sqlite3
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from anki_exam_mode.engine import Session
from anki_exam_mode.question_bank import bank_counts, load_questions, natural_key


class QuestionOrderTests(TestCase):
    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE cards (id, nid, did, lapses, ivl)')
        db.executemany('INSERT INTO cards VALUES (?, ?, ?, ?, ?)', [
            (1, 101, 10, 0, 0),
            (2, 102, 11, 1, 8),
            (3, 103, 10, 4, 2),
            (4, 102, 11, 6, 3),
            (5, 101, 12, 9, 1),
            (6, 104, 11, 10, 1),
        ])
        self.collection = SimpleNamespace(
            db=SimpleNamespace(all=lambda sql, *args: db.execute(sql, args).fetchall()),
            get_note=lambda note_id: SimpleNamespace(
                mid=1, items=lambda: {'Front': str(note_id), 'Back': 'Answer' if note_id != 104 else ''}.items(),
            ),
        )

    def test_order_applies_to_compatible_questions_before_limit(self):
        expected = {
            'most_lapses': [2, 3],
            'shortest_interval': [3, 2],
            'oldest_added': [1, 2],
            'latest_added': [3, 2],
            'random': [3, 2],
        }
        mapping = {'question': 'Front', 'answer': 'Back'}
        for order, card_ids in expected.items():
            with self.subTest(order=order):
                questions, skipped = load_questions(self.collection, [10, 11], lambda _: mapping, order)
                self.assertEqual(skipped, 1)
                self.assertEqual(len(questions), 3)
                with patch('anki_exam_mode.engine.random.shuffle', side_effect=list.reverse):
                    session = Session(questions, 2, random_order=(order == 'random'))
                self.assertEqual([question.card_id for question in session.questions], card_ids)


    def test_question_metadata_uses_selected_card_deck_and_note_tags(self):
        original = self.collection.get_note
        def tagged(nid):
            note = original(nid)
            note.tags = ['Geography::Capitals']
            return note
        self.collection.get_note = tagged
        questions, _ = load_questions(self.collection, [10, 11], lambda _: {'question': 'Front', 'answer': 'Back'})
        self.assertEqual([(q.deck_id, q.tags) for q in questions],
                         [(10, ('Geography::Capitals',)), (11, ('Geography::Capitals',)), (10, ('Geography::Capitals',))])

    def test_manual_exclusions_precede_mapping_and_sampling(self):
        mapping = {'question': 'Front', 'answer': 'Back'}
        questions, skipped = load_questions(self.collection, [10, 11], lambda _: mapping,
                                            excluded_note_ids={101, 104})
        self.assertEqual([q.note_id for q in questions], [102, 103])
        self.assertEqual(skipped, 0)  # excluded notes are not incompatible
        practice, skipped = load_questions(self.collection, [10, 11], lambda _: mapping)
        self.assertEqual([q.note_id for q in practice], [101, 102, 103])
        self.assertEqual(skipped, 1)
        counts = bank_counts(self.collection, [10, 11], lambda _: mapping, {101, 104})
        self.assertEqual(counts, dict(compatible=3, incompatible=1, unmapped=0, excluded=2,
                                      excluded_compatible=1, excluded_incompatible=1, excluded_unmapped=0))
        unmapped = bank_counts(self.collection, [10, 11], lambda _: None, {101})
        self.assertEqual(unmapped['unmapped'], 4)
        self.assertEqual(unmapped['excluded_unmapped'], 1)

    def test_card_position_uses_new_and_original_positions(self):
        self.collection.get_card = lambda cid: {
            1: SimpleNamespace(type=2, due=9999, original_position=None),
            2: SimpleNamespace(type=2, due=1, original_position=20),
            3: SimpleNamespace(type=0, due=9, odid=1, odue=7),
            4: SimpleNamespace(type=0, due=2, odid=0, odue=0),
            6: SimpleNamespace(type=0, due=0, odid=0, odue=0),
        }[cid]
        mapping = {'question': 'Front', 'answer': 'Back'}
        for direction, expected in [('asc', [102, 103, 101]), ('desc', [103, 102, 101])]:
            questions, _ = load_questions(self.collection, [10, 11], lambda _: mapping, 'card_position',
                                          order_direction=direction)
            self.assertEqual([q.note_id for q in questions], expected)

    def test_custom_field_natural_sort_and_missing_values(self):
        values = {101: '<b>10</b>', 102: '2', 103: '&nbsp;', 104: '1'}
        self.collection.get_note = lambda nid: SimpleNamespace(mid=1, items=lambda: {
            'Front': str(nid), 'Back': 'Answer', 'Number': values[nid],
        }.items())
        mapping = {'question': 'Front', 'answer': 'Back'}
        for direction, expected in [('asc', [104, 102, 101, 103]), ('desc', [101, 102, 104, 103])]:
            questions, _ = load_questions(self.collection, [10, 11], lambda _: mapping, 'custom_field',
                                          order_field='Number', order_direction=direction)
            self.assertEqual([q.note_id for q in questions], expected)
        values[102] = '10'
        questions, _ = load_questions(self.collection, [10, 11], lambda _: mapping, 'custom_field',
                                      order_field='Number', order_direction='desc')
        self.assertEqual([q.note_id for q in questions], [101, 102, 104, 103])
        self.assertLess(natural_key('Chapter 2'), natural_key('Chapter 10'))
        self.assertLess(natural_key('-1.5'), natural_key('2'))
        self.assertIsNone(natural_key('<br>[sound:a.mp3]'))
