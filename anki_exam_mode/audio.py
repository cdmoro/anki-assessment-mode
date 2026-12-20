"""Render Anki AV markup without exposing internal playback tokens."""

import re

AV_MARKUP = re.compile(r'\[sound:[^\]]*\]|\[/?anki:[^\]]*\]', re.I)


def strip_audio(html):
    return AV_MARKUP.sub('', html)


def extract_audio(html):
    from aqt import mw
    from anki.template import av_tags_to_native

    if mw is None or mw.col is None or not AV_MARKUP.search(html):
        return strip_audio(html), []
    extracted = mw.col._backend.extract_av_tags(text=html, question_side=True)
    return strip_audio(extracted.text), av_tags_to_native(extracted.av_tags)


def play_audio(tags):
    if tags:
        from aqt.sound import av_player
        av_player.play_tags(tags)


def stop_audio():
    from aqt.sound import av_player
    av_player.stop_and_clear_queue()


class AudioLinks:
    """Playback links for rich-text review panels, scoped to a single render."""

    def __init__(self):
        self.tracks = []

    def field(self, html):
        clean, tags = extract_audio(html)
        if tags:
            index = len(self.tracks)
            self.tracks.append(tags)
            clean += f' <a href="assessment-audio:{index}">▶ Play audio</a>'
        return clean

    def clicked(self, url):
        if url.scheme() != 'assessment-audio':
            return False
        try:
            index = int(url.path())
            if 0 <= index < len(self.tracks):
                play_audio(self.tracks[index])
        except ValueError:
            pass
        return True
