import tempfile
import unittest

from anki_exam_mode.engine import normalize
from anki_exam_mode.mappings import MappingStore, known_mapping, suggested_mapping, valid_mapping


class MappingTests(unittest.TestCase):
    def test_mappings_are_reused_per_note_type_and_profile(self):
        first = {'question': 'Prompt', 'answer': 'Answer'}
        second = {'question': 'Front', 'answer': 'Back'}
        with tempfile.TemporaryDirectory() as primary, tempfile.TemporaryDirectory() as other:
            MappingStore(primary).save(1, first)
            MappingStore(primary).save(2, second)
            self.assertEqual(MappingStore(primary).get(1), first)
            self.assertEqual(MappingStore(primary).get(2), second)
            self.assertIsNone(MappingStore(other).get(1))

    def test_suggested_mapping_preserves_sparse_option_letters(self):
        fields = {'Question': 'Prompt', 'Correct answers': 'C', 'Option A': 'A', 'Option C': 'C'}
        mapping = suggested_mapping(fields)
        self.assertTrue(valid_mapping(mapping, fields))
        self.assertEqual(normalize(1, fields, mapping).correct_indices, (1,))
        self.assertFalse(valid_mapping(mapping, list(fields.keys())[:-1]))

    def test_mapping_rejects_duplicate_option_fields(self):
        mapping = {'question': 'Prompt', 'answer': 'Answer', 'options': ['Option', 'Option']}
        self.assertFalse(valid_mapping(mapping, ['Prompt', 'Answer', 'Option']))

    def test_suggested_mapping_carries_optional_feedback_fields(self):
        for fields in (
            {'Front': 'Prompt', 'Back': 'Answer'},
            {'Question': 'Prompt', 'Correct answers': 'A', 'Option A': 'Answer'},
        ):
            with self.subTest(fields=fields):
                fields.update(Explanation='<b>Why</b>', Source='TestPrep.uk')
                question = normalize(1, fields, suggested_mapping(fields))
                self.assertEqual(question.explanation, '<b>Why</b>')
                self.assertEqual(question.source, 'TestPrep.uk')

    def test_suggest_mixed_option_naming_and_case(self):
        fields = {
            'question': 'Prompt', 'Header': 'Title', 'Correct Answers': '1,4',
            'OPTION A': 'First', 'option_2': 'Second', 'Option-D': 'Fourth',
            'Explanation': 'Why', 'source': 'Reference',
        }
        mapping = suggested_mapping(fields)
        self.assertEqual(mapping, {
            'question': 'question', 'answer': 'Correct Answers',
            'options': ['OPTION A', 'option_2', '', 'Option-D'],
            'format': 'auto', 'explanation': 'Explanation', 'source': 'source',
        })
        self.assertEqual(normalize(1, fields, mapping).correct_indices, (0, 2))
        self.assertIsNone(known_mapping(fields))

    def test_suggest_partial_and_ambiguous_fields(self):
        self.assertEqual(suggested_mapping(['Question', 'Header']), {'question': 'Question'})
        mapping = suggested_mapping(['Question', 'question', 'Answer key', 'Option A', 'Option_1', 'Option B'])
        self.assertNotIn('question', mapping)
        self.assertEqual(mapping['options'], ['', 'Option B'])
        self.assertEqual(mapping['answer'], 'Answer key')
        self.assertIsNone(known_mapping(['Question', 'Correct answers', 'Option A', 'Option_1']))

    def test_known_mapping_remains_automatic(self):
        fields = ['Question', 'Correct answers', 'Option A', 'Option C', 'Explanation']
        self.assertEqual(known_mapping(fields)['format'], 'letters')
        self.assertEqual(known_mapping(fields)['options'], ['Option A', '', 'Option C'])
        self.assertEqual(known_mapping(['Front', 'Back']), {'question': 'Front', 'answer': 'Back'})
        self.assertIsNone(known_mapping(['Front', 'Back', 'Option 1']))
