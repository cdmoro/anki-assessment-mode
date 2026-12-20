import tempfile
import unittest

from anki_exam_mode.settings import ExamSettings


class SettingsTests(unittest.TestCase):
    def test_deck_snapshots_independent_of_presets_and_profiles(self):
        with tempfile.TemporaryDirectory() as profile, tempfile.TemporaryDirectory() as other:
            settings = ExamSettings(profile)
            rules = {'mode': 'exam', 'count': 24, 'mark': 18, 'mark_unit': 'answers'}
            settings.save(presets={'Life exam': {'count': 24}})
            settings.remember_deck(10, rules)
            settings.remember_deck(20, {'mode': 'practice', 'count': 10})
            settings.save(presets={'Life exam': {'count': 30}})
            restored = ExamSettings(profile)
            self.assertEqual(restored.deck_rules(10), rules)
            self.assertEqual(restored.deck_rules(20), {'mode': 'practice', 'count': 10})
            self.assertEqual(restored.deck_rules(30), {})
            self.assertEqual(ExamSettings(other).deck_rules(10), {})
            restored.remember_deck(10, {'mode': 'practice', 'count': 15})
            self.assertEqual(restored.deck_rules(10), {'mode': 'practice', 'count': 15})
            self.assertEqual(restored.deck_rules(20), {'mode': 'practice', 'count': 10})
            self.assertEqual(restored.presets['Life exam'], {'count': 30})

    def test_malformed_deck_settings(self):
        with tempfile.TemporaryDirectory() as profile:
            settings = ExamSettings(profile)
            settings.save(deck_rules=['invalid'])
            self.assertEqual(settings.deck_rules(1), {})
            settings.remember_deck(1, {'mode': 'exam', 'count': 12})
            self.assertEqual(ExamSettings(profile).deck_rules(1), {'mode': 'exam', 'count': 12})

    def test_presets_and_remember_toggle(self):
        with tempfile.TemporaryDirectory() as profile:
            settings = ExamSettings(profile)
            self.assertTrue(settings.remember_deck_enabled)
            self.assertEqual(settings.default_mode, 'practice')
            settings.put_preset('Life exam', {'count': 24, 'mode': 'exam', 'mark': 18, 'mark_unit': 'answers'})
            self.assertNotIn('mode', settings.presets['Life exam'])
            original = settings.presets['Life exam']
            settings.rename_preset('Life exam', 'Renamed')
            self.assertEqual(settings.presets['Renamed'], original)
            settings.put_preset('Copy', original)
            with self.assertRaises(ValueError):
                settings.rename_preset('Renamed', 'Copy')
            settings.remember_deck(10, {'count': 10, 'mode': 'exam'})
            settings.save(remember_deck=False, default_mode='exam',
                          default_rules={'count': 8, 'mark_unit': 'answers', 'mark': 9})
            settings.remember_deck(10, {'count': 20, 'mode': 'practice'})
            loaded = ExamSettings(profile)
            self.assertEqual(loaded.deck_rules(10), {'count': 10, 'mode': 'exam'})
            self.assertFalse(loaded.remember_deck_enabled)
            self.assertEqual(loaded.default_mode, 'exam')
            self.assertEqual(loaded.default_rules['count'], 8)
            self.assertEqual(loaded.default_rules['mark'], 8)
            loaded.delete_preset('Renamed')
            self.assertEqual(loaded.presets['Copy'], original)

    def test_custom_order_roundtrip(self):
        from anki_exam_mode.settings import normalize_rules
        rules = {'question_order': 'custom_field', 'order_field': 'Number', 'order_direction': 'desc'}
        with tempfile.TemporaryDirectory() as profile:
            settings = ExamSettings(profile)
            settings.put_preset('Ordered', rules)
            settings.remember_deck(5, rules)
            settings = ExamSettings(profile)
            self.assertEqual(settings.deck_rules(5), rules)
            for key, value in rules.items():
                self.assertEqual(settings.presets['Ordered'][key], value)
        self.assertEqual(normalize_rules({'question_order': 'card_position'})['question_order'], 'card_position')
        self.assertEqual(normalize_rules({'order_direction': 'invalid'})['order_direction'], 'asc')


    def test_recent_visibility_and_legacy_default_preset(self):
        with tempfile.TemporaryDirectory() as profile:
            settings = ExamSettings(profile)
            self.assertTrue(settings.show_recent_assessments)
            settings.put_preset('Old', {'count': 15})
            settings.remember_deck(1, {'count': 12, 'mode': 'exam'})
            settings.save(default_preset='Old', show_recent_assessments=False)
            restored = ExamSettings(profile)
            self.assertFalse(restored.show_recent_assessments)
            self.assertNotIn('default_preset', restored.data)
            self.assertEqual(restored.presets['Old']['count'], 15)
            self.assertEqual(restored.deck_rules(1)['count'], 12)
            restored.save(show_recent_assessments=True)
            self.assertTrue(ExamSettings(profile).show_recent_assessments)
            with self.assertRaises(ValueError):
                restored.put_preset('No preset', {})
