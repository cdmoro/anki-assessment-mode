import unittest

from anki_exam_mode.overview_button import BUTTON_ID, COMMAND, insert_button


class OverviewButtonTests(unittest.TestCase):
    def test_insert_inside_study_cell_independent_of_language(self):
        table = '<table><tr><td>counts</td><td><button class="" id="study" autofocus>Jetzt lernen</button></td></tr></table>'
        button = f'<button id="{BUTTON_ID}" onclick="pycmd(\'{COMMAND}\')">Assessment…</button>'
        result, inserted = insert_button(table, button)
        self.assertTrue(inserted)
        self.assertIn('Jetzt lernen</button><div', result)
        self.assertIn(button + '</div></td>', result)
        self.assertEqual(result.count('autofocus'), 1)
        self.assertEqual(insert_button(result, button), (result, True))

    def test_missing_study_button_leaves_markup_unchanged(self):
        html = '<div>Daily reviews finished.</div>'
        self.assertEqual(insert_button(html, '<button>Assessment…</button>'), (html, False))
