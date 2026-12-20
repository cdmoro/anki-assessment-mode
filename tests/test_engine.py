import unittest
from unittest.mock import patch
import importlib.util
import sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('engine',Path(__file__).parents[1]/'anki_exam_mode'/'engine.py')
e=importlib.util.module_from_spec(spec); sys.modules['engine']=e; spec.loader.exec_module(e)
class Tests(unittest.TestCase):
    def test_mixed(self):
        a=e.normalize(1,{'Front':'Q','Back':'A'},{'question':'Front','answer':'Back'})
        b=e.normalize(2,{'Q':'Q','A':'a','C':'c','R':'A,C'},{'question':'Q','answer':'R','options':['A','B','C']})
        s=e.Session([a,b],2,75,False); s.responses={0:True,1:(0,1)}
        self.assertEqual(s.results()['score'],100)
        s.responses[1]=(0,); self.assertFalse(s.results()['passed'])
    def test_pass_mark_units(self):
        question = e.Question(1, 'Q', ('A',))
        questions = [question] * 24
        for unit, mark, threshold in [('percent', 75, 18), ('answers', 18, 18), ('percent', 76, 19)]:
            session = e.Session(questions, 24, mark, pass_mark_unit=unit)
            self.assertEqual(session.required_correct, threshold)
            session.responses = {i: True for i in range(threshold - 1)}
            self.assertFalse(session.results()['passed'])
            session.responses[threshold - 1] = True
            self.assertTrue(session.results()['passed'])
        with self.assertRaises(ValueError):
            e.Session(questions, 4, 5, pass_mark_unit='answers')

    def test_invalid(self):
        with self.assertRaises(ValueError): e.normalize(1,{'Q':'Q','R':'B','A':'a'},{'question':'Q','answer':'R','options':['A']})
    def test_answer_key_detection(self):
        slots = [(0, 'New York'), (1, 'London'), (2, 'Paris')]
        for key in ('1, 2; 3', ' 1  2 3 ', 'A,B; C', 'a\n B  c', 'New York; London, Paris'):
            with self.subTest(key=key):
                self.assertEqual(e.correct_options(key, slots, 'auto', None), (0, 1, 2))
        self.assertEqual(e.correct_options('B', slots, 'auto', None), (1,))
        self.assertEqual(e.correct_options('A | C', slots, 'letters', '|'), (0, 2))
        self.assertEqual(e.correct_options('New York', slots, 'auto', None), (0,))
        self.assertEqual(e.correct_options('3', [(0, 'First'), (2, 'Third')], 'numbers', None), (1,))
        with self.assertRaisesRegex(ValueError, 'matches different options'):
            e.correct_options('B', [(0, 'B'), (1, 'C')], 'auto', None)
        self.assertEqual(e.correct_options('B', [(0, 'B'), (1, 'C')], 'text', None), (0,))
        self.assertEqual(e.parse_answer_key('A,  C', slots, 'auto', None), ((0, 2), 'letters', (',',)))
        self.assertEqual(e.parse_answer_key('1  2; 3', slots, 'auto', None), ((0, 1, 2), 'numbers', (';', ' ')))
    def test_recall(self):
        q=e.Question(1,'Q',('A',),('A','B'),(0,)); s=e.Session([q],1,75,False,True); s.responses[0]=True; self.assertTrue(s.results()['passed'])
    def test_unanswered(self):
        q=e.Question(1,'Q',('A',)); s=e.Session([q],1); self.assertEqual(s.results()['unanswered'],1)
    def test_shuffle_multiple_answers(self):
        q=e.Question(1,'Q',('a','c'),('a','b','c','d'),(0,2))
        with patch.object(e.random,'shuffle',side_effect=lambda x:x.reverse()):
            s=e.Session([q],1,100,False,False,True)
        self.assertEqual(s.questions[0].options,('d','c','b','a'))
        self.assertEqual(s.questions[0].correct_indices,(1,3))
        self.assertTrue(s.grade(0,(3,1)))
        self.assertFalse(s.grade(0,(0,2)))
        self.assertEqual(q.options,('a','b','c','d'))
        self.assertEqual(s.questions[0].options,('d','c','b','a'))
    def test_shuffle_single_answer_and_basic(self):
        q=e.Question(1,'Q',('a',),('a','b'),(0,)); b=e.Question(2,'Q',('A',))
        with patch.object(e.random,'shuffle',side_effect=lambda x:x.reverse()):
            s=e.Session([q,b],2,100,False,False,True)
        self.assertTrue(s.grade(0,(1,)))
        self.assertIs(s.questions[1],b)
        self.assertTrue(s.grade(1,True))
    def test_shuffle_disabled_or_recall(self):
        q=e.Question(1,'Q',('a',),('a','b'),(0,))
        with patch.object(e.random,'shuffle') as shuffle:
            self.assertIs(e.Session([q],1,75,False,False,False).questions[0],q)
            self.assertIs(e.Session([q],1,75,False,True,True).questions[0],q)
            shuffle.assert_not_called()
