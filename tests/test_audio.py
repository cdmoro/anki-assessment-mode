import unittest

from anki_exam_mode.audio import strip_audio


class AudioMarkupTests(unittest.TestCase):
    def test_strip_internal_media_markers(self):
        self.assertEqual(strip_audio('<b>Hello</b> [sound:hello.mp3] [anki:play:q:0]'), '<b>Hello</b>  ')
        self.assertEqual(strip_audio('[anki:tts lang=it_IT]ciao[/anki:tts]'), 'ciao')
        self.assertEqual(strip_audio('A [reference]'), 'A [reference]')
