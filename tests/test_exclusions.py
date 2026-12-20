import tempfile
import unittest

from anki_exam_mode.exclusions import ExclusionStore


class ExclusionTests(unittest.TestCase):
    def test_persistence_bulk_restore_and_idempotence(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ExclusionStore(directory)
            store.exclude([(123, 'What?', 'Deck'), (456, 'Why?', 'Other')])
            records = {row.note_id: row for row in store.records()}
            self.assertEqual(store.ids(), {123, 456})
            store.exclude([(123, 'Changed prompt', 'New deck')])
            self.assertEqual({row.note_id: row for row in store.records()}, records)
            reloaded = ExclusionStore(directory)
            reloaded.restore([123, 999])
            self.assertEqual(reloaded.ids(), {456})
            self.assertEqual(reloaded.records()[0].prompt, 'Why?')
            reloaded.restore([456])
            self.assertEqual(ExclusionStore(directory).records(), [])
