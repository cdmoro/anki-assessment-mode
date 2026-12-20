import unittest

from anki_exam_mode.answer_layout import boolean_options


class AnswerLayoutTests(unittest.TestCase):
    def test_true_false_pairs_and_display_order(self):
        for labels in (
            ('True', 'False'),
            (' VERDADERO ', 'falso'),
            ('Vrai', 'Faux'),
            ('Wahr', 'Falsch'),
            ('Verdadeiro', 'Falso'),
            ('Vero', 'Falso'),
            ('Prawda', 'Fałsz'),
            ('正しい', '間違い'),
            ('참', '거짓'),
            ('正确', '错误'),
        ):
            with self.subTest(labels=labels):
                self.assertEqual(boolean_options(labels), ('True or false', ('✓', '×')))
                self.assertEqual(boolean_options(labels[::-1]), ('True or false', ('×', '✓')))

    def test_yes_no_pairs(self):
        for labels in (
            ('YES', 'NO'), ('Si\u0301', 'No'), ('Sim', 'Não'), ('Oui', 'Non'),
            ('Sì', 'No'), ('Ja', 'Nein'), ('Tak', 'Nie'), ('はい', 'いいえ'),
            ('예', '아니요'), ('نعم', 'لا'), ('כן', 'לא'),
        ):
            with self.subTest(labels=labels):
                self.assertEqual(boolean_options(labels), ('Yes or no', ('✓', '×')))
                self.assertEqual(boolean_options(labels[::-1]), ('Yes or no', ('×', '✓')))

    def test_no_guessing_for_other_pairs(self):
        for labels in (
            ('London', 'Edinburgh'), ('True', 'No'), ('True', 'True'),
            ('Yes, sometimes', 'No'), ('True', 'False', 'Unknown'), ('A', 'B'), ('True',),
            ('True\ufffc', 'False'),
        ):
            with self.subTest(labels=labels):
                self.assertIsNone(boolean_options(labels))
