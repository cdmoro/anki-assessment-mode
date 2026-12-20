import json
from pathlib import Path
import tempfile
import unittest

from anki_exam_mode.data_export import write_export
from anki_exam_mode.engine import Question, Session
from anki_exam_mode.exclusions import ExclusionStore
from anki_exam_mode.history import HistoryStore
from anki_exam_mode.pending import PendingSession, PendingStore
from anki_exam_mode.settings import ExamSettings, DEFAULT_RULES


class DataExportTests(unittest.TestCase):
    def test_exports_completed_history_presets_and_exclusions_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = ExamSettings(directory)
            settings.put_preset('Sample', DEFAULT_RULES)
            session = Session([Question(1, 'Q', ('A',))], 1)
            session.responses[0] = True
            HistoryStore(directory).record(1, 'Deck', 'exam', session, 20, DEFAULT_RULES)
            pending = PendingSession.new(1, 'practice', DEFAULT_RULES, session)
            PendingStore(directory).begin(pending, {})
            ExclusionStore(directory).exclude([(42, 'Excluded question', 'Deck')])
            for kind in ('history', 'presets', 'exclusions'):
                destination = Path(directory) / f'{kind}.json'
                write_export(directory, kind, destination)
                exported = json.loads(destination.read_text())
                self.assertEqual(exported['type'], kind)
                self.assertEqual(exported['format_version'], 1)
                data = exported['data']
                if kind == 'history':
                    self.assertEqual(len(data), 1)
                    self.assertEqual(data[0]['correct'], 1)
                elif kind == 'presets':
                    self.assertNotIn('default_preset', data)
                    self.assertEqual(data['presets']['Sample'], DEFAULT_RULES)
                else:
                    self.assertEqual(data[0]['note_id'], 42)
            self.assertEqual(PendingStore(directory).sessions(1)['practice'].token, pending.token)
