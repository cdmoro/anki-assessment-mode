"""Capture actual add-on dialogs with Anki's bundled Qt and disposable demo data.

Run from the repository root with the Anki Python interpreter and app_packages
on PYTHONPATH. Never opens or modifies the user's Anki profile.
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import aqt
from anki.collection import Collection
from anki.lang import set_lang
from aqt.addons import AddonManager
from aqt.profiles import ProfileManager
from aqt.qt import QAction, QApplication, QDialog, QDir, QMainWindow, QUrl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from desktop_smoke import prepare, PROFILE, DECK
from complex_decks import BANK, CUSTOM_MAPPING, SUBDECKS


def capture(app, dialog, output, name, size=None):
    if size:
        dialog.resize(*size)
    dialog.show()
    app.processEvents()
    app.processEvents()
    if not dialog.grab().save(str(output / (name + '.png'))):
        raise RuntimeError(f'Could not save {name}')
    dialog.hide()
    print(f'Captured {name}', flush=True)


def capture_home(window, output, chromium, directory):
    """Render Anki's real deck-browser/toolbar HTML using a headless Chromium.

    Qt's WebEngine requires a window server on some macOS setups. The HTML,
    deck data, hook, bundled styles and toolbar are still Anki's own.
    """
    from aqt.deckbrowser import DeckBrowser, RenderData
    from aqt.toolbar import Toolbar
    from aqt.theme import theme_manager
    from aqt.webview import AnkiWebView

    assets = Path(aqt.__file__).resolve().parent.parent / '_aqt/data/web'
    directory = directory / 'home-preview'
    directory.mkdir()

    class CaptureWeb:
        def __init__(self, name):
            self.path = directory / (name + '.html')

        def set_bridge_command(self, *args):
            pass

        def adjustHeightToFit(self):
            pass

        def stdHtml(self, body, *, css=(), **kwargs):
            # Match the native webview's base styling, then add the view CSS.
            base = (assets / 'css/webview.css').read_text()
            standard = AnkiWebView.standard_css(SimpleNamespace(
                font=window.font, logicalDpiX=window.logicalDpiX, app_zoom_factor=lambda: 1))
            view_styles = '\n'.join((assets / name).read_text() for name in css)
            body = body.replace('/_anki/imgs/', (assets / 'imgs').as_uri() + '/')
            self.path.write_text(
                '<!doctype html><html dir="ltr" data-bs-theme="light"><head>'
                f'<meta charset="utf-8"><style>{base}\n{standard}\n{view_styles}</style></head>'
                f'<body class="{theme_manager.body_class(night_mode=False)}">{body}</body></html>',
                encoding='utf-8')

    window.web = CaptureWeb('decks')
    window.bottomWeb = CaptureWeb('bottom')
    top = CaptureWeb('top')
    toolbar = Toolbar(window, top)
    toolbar.draw()
    browser = DeckBrowser(window)
    col = window.col
    browser._render_data = RenderData(col.sched.deck_due_tree(), col.decks.get_current_id(),
                                      col.studied_today(), not col.v3_scheduler())
    # Calls Anki's own renderer, including deck_browser_will_render_content.
    browser._DeckBrowser__renderPage(None)
    assert 'anki-assessment-recent' in window.web.path.read_text()

    home = directory / 'home.html'
    home.write_text(
        '<!doctype html><html><head><style>body{margin:0;background:#f5f5f5;'
        'height:100vh;display:flex;flex-direction:column}iframe{width:100%;border:0;display:block}'
        '#top{height:54px}#decks{flex:1}#bottom{height:54px}</style></head><body>'
        '<iframe id="top" src="top.html"></iframe><iframe id="decks" src="decks.html"></iframe>'
        '<iframe id="bottom" src="bottom.html"></iframe></body></html>', encoding='utf-8')
    destination = output / '08-home-recent-assessments.png'
    subprocess.run([str(chromium), '--headless', '--no-sandbox', '--single-process', '--no-zygote',
                    '--disable-gpu', '--allow-file-access-from-files',
                    f'--user-data-dir={directory / "chromium"}', '--window-size=1000,700',
                    f'--screenshot={destination}', home.as_uri()],
                   check=True, capture_output=True, timeout=30)
    if not destination.is_file():
        raise RuntimeError('Could not capture deck browser')
    print('Captured 08-home-recent-assessments', flush=True)


def main(output, chromium=None):
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    QDir.addSearchPath('icons', str(Path(aqt.__file__).resolve().parent.parent / '_aqt/data/qt/icons'))
    set_lang('en_US')
    with TemporaryDirectory(prefix='assessment-release-') as tmp:
        base = Path(tmp)
        manager = ProfileManager(base)
        manager.setupMeta()
        prepare(base, manager)
        assert manager.load(PROFILE)
        window = QMainWindow()
        window.pm = manager
        window.form = SimpleNamespace(menuTools=window.menuBar().addMenu('Tools'), actionAdd_ons=QAction(window))
        window.col = Collection(str(Path(manager.profileFolder()) / 'collection.anki2'))
        aqt.mw = window
        AddonManager(window).loadAddons()
        from anki_exam_mode import desktop
        from anki_exam_mode.engine import Session
        from anki_exam_mode.mappings import MappingStore, known_mapping
        from anki_exam_mode.question_bank import load_questions
        from anki_exam_mode.history import HistoryStore
        from anki_exam_mode.history_dialog import HistoryDialog
        from anki_exam_mode.results import ResultsDialog, OpenAnswerReviewDialog
        from anki_exam_mode.exclusion_dialog import ExclusionController
        from anki_exam_mode.settings import DEFAULT_RULES, DEFAULT_ACCENT, ExamSettings

        col = window.col
        store = MappingStore(manager.profileFolder())
        store.save(col.models.by_name('Practice Lab · Custom Choices')['id'], CUSTOM_MAPPING)
        deck = col.decks.id(BANK)
        ids = [col.decks.id(f'{BANK}::{name}') for name in SUBDECKS]
        title = 'Life in the UK'
        col.decks.remove([col.decks.id(f'{BANK}::{SUBDECKS[2]}::Diagnostics')])
        col.decks.rename(deck, title)
        questions, skipped = load_questions(col, ids, lambda note: store.get(note.mid) or known_mapping(list(note.keys())))
        assert len(questions) == 72 and skipped == 0
        media = col.media.dir()
        url = QUrl.fromLocalFile(str(Path(media)) + '/')
        rules = {**DEFAULT_RULES, 'minutes': 45, 'require_all': True}
        def grab_setup(dialog):
            capture(app, dialog, output, '01-setup', (650, 620))
            return QDialog.DialogCode.Rejected
        ExamSettings(manager.profileFolder()).remember_deck(deck, {**rules, 'mode': 'exam'})
        with patch.object(QDialog, 'exec', grab_setup):
            desktop.start(initial_deck_id=deck, initial_mode='exam')

        def find(prompt):
            return next(q for q in questions if q.prompt == prompt)

        multi = find('Which two are Crown Dependencies?')
        open_q = find('What does MP stand for?')
        bank = [multi, open_q] + [q for q in questions if q not in (multi, open_q)][:22]
        practice_bank = bank[2:6] + bank[:2] + bank[6:]
        session = Session(practice_bank, 24, random_order=False, allow_hints=True)
        for i in range(4):
            q = session.questions[i]
            session.responses[i] = q.correct_indices if q.options else True
        exam = desktop.ExamDialog(session, 0, media, title, exclusions=ExclusionController(window))
        exam.jump(4)
        exam.select_option(0)
        exam.select_option(1)
        exam.advance()
        capture(app, exam, output, '02-practice-feedback', (850, 745))
        exam.jump(5)
        exam.request_hint()
        exam.request_hint()
        capture(app, exam, output, '03-recall-hint', (850, 480))
        exam.timer.stop()
        exam.deleteLater()

        timed_q = find('Which playwright wrote Macbeth?')
        session = Session([timed_q] + [q for q in bank if q != timed_q][:23], 24, random_order=False)
        exam = desktop.ExamDialog(session, 45, media, title, require_all=True, strict=True)
        exam.select_option(0)
        capture(app, exam, output, '04-timed-exam', (850, 530))
        exam.timer.stop()
        exam.deleteLater()

        open_questions = [q for q in questions if not q.options][:4]
        review_session = Session(open_questions, len(open_questions), random_order=False)
        responses = {i: q.answers[0] for i, q in enumerate(open_questions)}
        responses[0] = 'Member of Parliament'
        responses[1] = 'United Kingdom'
        responses[2] = 'Cardiff'
        review = OpenAnswerReviewDialog(window, review_session, responses, url, DEFAULT_ACCENT)
        capture(app, review, output, '05-self-grading', (940, 580))

        history = HistoryStore(manager.profileFolder())
        def completed(correct):
            s = Session(bank, 24, random_order=False)
            for i, q in enumerate(s.questions):
                if i < correct:
                    s.responses[i] = q.correct_indices if q.options else True
                else:
                    s.responses[i] = () if q.options else False
            return s
        today = datetime.now(timezone.utc).replace(hour=10, minute=30, second=0, microsecond=0)
        for i, correct in enumerate((14, 16, 15, 18, 20, 22)):
            history.record(deck, title, 'practice' if i % 2 == 0 else 'exam', completed(correct),
                           1100 - 65 * i, rules, completed_at=today - timedelta(days=6-i))
        final = completed(22)
        final.allow_hints = True
        final.request_hint(0)
        final.request_hint(1)
        results = ResultsDialog(window, final, title, 775, url, DEFAULT_ACCENT,
                                view_history=lambda parent: None)
        capture(app, results, output, '06-results', (650, 420))
        dialog = HistoryDialog(window, history, col.decks.all_names_and_ids(), DEFAULT_ACCENT, deck_id=deck)
        capture(app, dialog, output, '07-history', (960, 880))
        if chromium:
            col.decks.rename(col.decks.id(DECK), 'General knowledge')
            col.decks.select(deck)
            if col.decks.get(deck).get('collapsed'):
                col.decks.collapse(deck)
            capture_home(window, output, chromium, base)
        col.close()
        aqt.mw = None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/release/screenshots')
    parser.add_argument('--chromium', type=Path, help='Headless Chromium executable for deck-list capture')
    args = parser.parse_args()
    main(args.output.resolve(), args.chromium)
