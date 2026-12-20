"""Prepare and exercise an explicitly disposable Anki Desktop profile."""

import argparse
from dataclasses import replace
from pathlib import Path
from random import Random
import time
from types import MethodType, SimpleNamespace
from unittest.mock import patch

import aqt
from anki.collection import Collection
from anki.lang import set_lang
from aqt.addons import AddonManager
from aqt.overview import Overview, OverviewContent
from aqt.main import AnkiQt
from aqt.profiles import ProfileManager
from aqt.qt import (
    QAction, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDir, QFormLayout, QInputDialog, QLabel, QListWidget,
    QMainWindow, QMenu, QMessageBox, QPushButton, QRadioButton, QScrollArea, QSpinBox, QTextBrowser, QTextDocument, QTimer, Qt, QUrl, QWidget, sip,
)
from PyQt6.QtTest import QTest

from complex_decks import (
    BANK, CUSTOM_MAPPING, INVALID_PROMPT, REVERSE_PROMPT, SHORTEST_INTERVAL, SUBDECKS,
    TOP_LAPSES, populate_complex_decks,
)


PROFILE = 'Exam Mode Test'
DECK = 'Exam Mode Samples'
MARKER = '.exam-mode-disposable'
FIELDS = ['Prompt', 'Choice 1', 'Choice 2', 'Choice 3', 'Key']
MAPPING = {'question': 'Prompt', 'answer': 'Key', 'options': FIELDS[1:4], 'format': 'numbers'}


def configure_choice_mapping(dialog, mapping):
    def selector(name):
        return next(box for box in dialog.findChildren(QComboBox) if box.accessibleName() == name)

    def button(label):
        return next(widget for widget in dialog.findChildren(QPushButton) if widget.text() == label)

    direct, multiple_choice = dialog.findChildren(QRadioButton)
    assert multiple_choice.isChecked() and not direct.isChecked()
    assert selector('Question').currentData() == mapping['question']
    assert selector('Correct answer key').currentData() == mapping['answer']
    direct.click()
    assert selector('Answer').isVisibleTo(dialog)
    assert not selector('Answer key format').isVisibleTo(dialog)
    multiple_choice.click()
    assert not direct.isChecked()
    assert selector('Correct answer key').isVisibleTo(dialog)
    assert selector('Answer key format').isVisibleTo(dialog)
    for field, label in (('explanation', 'Explanation'), ('source', 'Source')):
        if field in mapping:
            assert selector(label).currentData() == mapping[field]
    for index, field in enumerate(mapping['options']):
        label = f'Option {chr(ord("A") + index)} / {index + 1}'
        if not any(box.accessibleName() == label for box in dialog.findChildren(QComboBox)):
            button('Add option').click()
        box = selector(label)
        if field.startswith('Choice '):
            assert box.currentData() == field
        else:
            box.setCurrentText(field)
    key_format = selector('Answer key format')
    assert key_format.currentData() == 'auto'
    detected = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Detected answer key')
    assert ('Numbers' if mapping['format'] == 'numbers' else 'Option text') in detected.text()
    if mapping['format'] != 'auto':
        key_format.setCurrentIndex(key_format.findData(mapping['format']))
    preview = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Sample note preview')
    assert 'Key in note:' in preview.text() and 'Correct options:' in preview.text(), preview.text()
    # Adding rows and increasing the preview height must not overlap the form or footer.
    dialog.show()
    QApplication.processEvents()
    scroll = dialog.findChild(QScrollArea)
    assert scroll is not None and scroll.widget().isAncestorOf(preview)
    for _ in range(8):
        button('Add option').click()
    QApplication.processEvents()
    scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
    QApplication.processEvents()
    source = selector('Source')
    assert preview.mapTo(scroll.widget(), preview.rect().topLeft()).y() >= source.mapTo(scroll.widget(), source.rect().bottomLeft()).y()
    assert preview.height() >= preview.heightForWidth(preview.width()), (preview.height(), preview.heightForWidth(preview.width()))
    assert scroll.geometry().bottom() < button('Save mapping').mapTo(dialog, button('Save mapping').rect().topLeft()).y()
    for _ in range(8):
        button('Remove last option').click()
    QApplication.processEvents()
    button('Save mapping').click()


def prepare(base, manager):
    manager.setLang('en_US')
    manager.create(PROFILE)
    assert manager.load(PROFILE)
    manager.save()
    addons = base / 'addons21'
    addons.mkdir(exist_ok=True)
    source = Path(__file__).resolve().parents[1] / 'anki_exam_mode'
    (addons / source.name).symlink_to(source, target_is_directory=True)
    collection = Collection(str(Path(manager.profileFolder()) / 'collection.anki2'))
    try:
        parent = collection.decks.id(DECK)
        child = collection.decks.id(DECK + '::Choices')
        basic = collection.models.by_name('Basic')
        note = collection.new_note(basic)
        note['Front'] = 'Which planet is known as the Red Planet?'
        note['Back'] = 'Mars'
        collection.add_note(note, parent)
        note_type = collection.models.new('Exam Mode Custom Choices')
        for field in FIELDS:
            collection.models.add_field(note_type, collection.models.new_field(field))
        template = collection.models.new_template('Question')
        template['qfmt'] = '{{Prompt}}'
        template['afmt'] = '{{FrontSide}}<hr id=answer>{{Key}}'
        collection.models.add_template(note_type, template)
        collection.models.add(note_type)
        for values in [
            ('Which number is prime?', '4', '5', '9', '2'),
            ('Select both even numbers.', '4', '', '8', '1,3'),
            ('Edinburgh is the capital of Scotland.', 'True', 'False', '', '1'),
        ]:
            note = collection.new_note(note_type)
            for field, value in zip(FIELDS, values):
                note[field] = value
            collection.add_note(note, child)
        populate_complex_decks(collection)
    finally:
        collection.close()


def smoke(manager, app):
    assert manager.load(PROFILE)
    window = QMainWindow()
    window.pm = manager
    window.form = SimpleNamespace(
        menuTools=window.menuBar().addMenu('Tools'), actionAdd_ons=QAction(window),
    )
    window.col = Collection(str(Path(manager.profileFolder()) / 'collection.anki2'))
    aqt.mw = window
    try:
        addons = AddonManager(window)
        addons.loadAddons()
        menu_action, = [action for action in window.form.menuTools.actions() if action.text() == 'Assessment Mode']
        exam_menu = menu_action.menu()
        assert [action.text() for action in exam_menu.actions() if not action.isSeparator()] == [
            'Start assessment…', 'Assessment history…', 'Excluded questions…', 'Manage presets…', 'Settings…',
        ]
        assert all(action.text() not in ('Start assessment…', 'Assessment history…', 'Excluded questions…')
                   for action in window.form.menuTools.actions())
        action, = [action for action in exam_menu.actions() if action.text() == 'Start assessment…']
        from anki_exam_mode import desktop
        from anki_exam_mode.engine import Question, Session
        from anki_exam_mode.exam_widgets import AnswerCard
        from anki_exam_mode.mappings import MappingStore
        from anki_exam_mode.settings import ExamSettings
        from anki_exam_mode.history import HistoryStore

        # Match the Material note type field capitalization and long option list.
        from anki_exam_mode.mapping_dialog import edit_mapping
        from anki_exam_mode.mappings import suggested_mapping, known_mapping
        sample = {
            'Question': 'Which person was known as Bloody Mary due to her religious persecutions during the Tudor period?',
            'Header': 'History',
            **{f'Option {letter}': value for letter, value in zip('ABCDEFGHIJ', ['Mary I', 'Elizabeth I', 'Mary II', 'Anne', '', '', '', '', '', ''])},
            'Correct Answers': 'A',
            'Explanation': 'A long explanation.',
            'Source': 'Practice test',
        }
        fake_note = SimpleNamespace(items=sample.items, note_type=lambda: {'name': 'Material (Multiple Choice - Tags)'})
        suggestion = suggested_mapping(sample)
        assert known_mapping(sample) is None

        def check_material_dialog(dialog):
            dialog.show()
            app.processEvents()
            selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
            assert selectors['Question'].currentData() == 'Question'
            assert selectors['Correct answer key'].currentData() == 'Correct Answers'
            assert selectors['Option J / 10'].currentData() == 'Option J'
            assert selectors['Explanation'].currentData() == 'Explanation'
            assert selectors['Source'].currentData() == 'Source'
            preview = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Sample note preview')
            assert 'Correct options: Mary I' in preview.text()
            scroll = dialog.findChild(QScrollArea)
            dialog.resize(500, 420)
            app.processEvents()
            assert scroll.verticalScrollBar().maximum() > 0
            scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            app.processEvents()
            form = dialog.findChild(QFormLayout)
            previous_bottom = -1
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
                if item is None or not form.isRowVisible(row):
                    continue
                geometry = item.geometry()
                assert geometry.top() > previous_bottom, (row, geometry, previous_bottom)
                previous_bottom = geometry.bottom()
            assert preview.height() >= preview.heightForWidth(preview.width())
            save = next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Save mapping')
            assert save.isEnabled() and save.isVisible()
            assert scroll.geometry().bottom() < save.mapTo(dialog, save.rect().topLeft()).y()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', check_material_dialog):
            assert edit_mapping(window, fake_note, suggestion, 'Blue') == suggestion

        tables = ('cards', 'notes', 'revlog', 'col', 'config', 'deck_config')
        before = {table: window.col.db.all(f'SELECT * FROM {table}') for table in tables}
        custom_id = window.col.models.by_name('Exam Mode Custom Choices')['id']
        store = MappingStore(manager.profileFolder())
        needs_mapping = store.get(custom_id) is None
        if needs_mapping:
            ExamSettings(manager.profileFolder()).save(presets={
                'Legacy exam': {'random_order': False, 'mode': 'practice'},
            })
            settings_action, = [action for action in exam_menu.actions() if action.text() == 'Settings…']

            def choose_accent(dialog):
                assert dialog.windowTitle() == 'Assessment Mode settings'
                next(swatch for swatch in dialog.findChildren(QPushButton) if swatch.toolTip() == 'Teal').click()
                next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Save').click()
                return dialog.result()

            with patch.object(QDialog, 'exec', choose_accent):
                settings_action.trigger()
        visited = []
        attempts = []
        original_exec = QDialog.exec
        real_exam_dialog = desktop.ExamDialog
        history = HistoryStore(manager.profileFolder())
        deck_id = window.col.decks.id(DECK)
        baseline_history = len(history.attempts(deck_id))

        def button(dialog, label):
            return next(widget for widget in dialog.findChildren(QPushButton) if widget.text() == label)

        def later(dialog, callback):
            def run():
                try:
                    callback()
                except BaseException as error:
                    visited.append(error)
                    dialog.reject()
            QTimer.singleShot(0, run)

        def route(dialog):
            if dialog.windowTitle() == 'Assessment setup':
                def configure():
                    count, *_ = dialog.findChildren(QSpinBox)
                    selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
                    selectors['Deck'].setCurrentText(DECK)
                    order = selectors['Question order']
                    preset = selectors['Preset']
                    mark = next(spin for spin in dialog.findChildren(QSpinBox) if spin.accessibleName() == 'Pass mark')
                    units = selectors['Pass mark unit']
                    assert preset.currentData() is None
                    if needs_mapping:
                        assert button(dialog, 'Practice').isChecked()
                        assert count.value() == 24 and order.currentData() == 'random'
                    else:
                        assert button(dialog, 'Exam').isChecked()
                        assert count.value() == 4 and mark.value() == 3 and units.currentData() == 'answers'
                        assert order.currentData() == 'most_lapses'
                        count.setValue(24)
                        units.setCurrentIndex(units.findData('percent'))
                        mark.setValue(75)
                    button(dialog, 'Exam').click()
                    assert button(dialog, 'Start exam').isEnabled()
                    units.setCurrentIndex(units.findData('answers'))
                    assert mark.value() == 18
                    count.setValue(12)
                    assert mark.maximum() == 12
                    count.setValue(24)
                    mark.setValue(18)
                    units.setCurrentIndex(units.findData('percent'))
                    assert mark.value() == 75
                    if needs_mapping:
                        preset.setCurrentText('Legacy exam')
                        assert order.currentData() == 'oldest_added'
                        assert button(dialog, 'Exam').isChecked()
                        order.setCurrentText('Most often forgotten (Most lapses)')
                        with patch.object(QInputDialog, 'getText', return_value=('Sample exam', True)):
                            button(dialog, 'Save preset…').click()
                    else:
                        count.setValue(1)
                        preset.setCurrentText('Sample exam')
                        assert count.value() == 24 and order.currentData() == 'most_lapses'
                    assert preset.currentText() == 'Sample exam'
                    assert button(dialog, 'Exam').isChecked()
                    button(dialog, 'Practice').click()
                    button(dialog, 'Start practice').click()
                later(dialog, configure)
            elif dialog.windowTitle() == 'Map note type fields':
                def map_fields():
                    configure_choice_mapping(dialog, MAPPING)
                    visited.append('mapping')
                later(dialog, map_fields)
            elif dialog.windowTitle() == 'Assessment results':
                def summarize():
                    labels = {label.text() for label in dialog.findChildren(QLabel)}
                    assert 'Pass mark: 75%' in labels and f'Assessment results · {DECK}' in labels, labels
                    if len(attempts) == 1:
                        assert {'75.0%', '3 / 4', 'Passed', 'Time taken: 18m 42s'}.issubset(labels), labels
                        button(dialog, 'Review mistakes').click()
                        button(dialog, 'View history').click()
                        button(dialog, 'Try again').click()
                    else:
                        assert {'0.0%', '0 / 4', 'Not passed'}.issubset(labels), labels
                        button(dialog, 'Close').click()
                    visited.append('summary')
                later(dialog, summarize)
            elif dialog.windowTitle() == 'Assessment history':
                def inspect_history():
                    assert dialog.deck.currentData() == deck_id
                    assert dialog.mode.currentData() == 'practice'
                    assert dialog.table.rowCount() == baseline_history + 1
                    assert dialog.table.item(0, 3).text() == '3/4'
                    assert dialog.table.item(0, 4).text() == '75.0%'
                    assert dialog.metrics['best'].text() == '75.0%'
                    dialog.mode.setCurrentIndex(dialog.mode.findData('exam'))
                    child_exam_count = len(history.attempts(window.col.decks.id(DECK + '::Choices'), 'exam'))
                    assert dialog.table.rowCount() == child_exam_count
                    assert dialog.metrics['count'].text() == str(child_exam_count)
                    dialog.mode.setCurrentIndex(dialog.mode.findData('practice'))
                    assert dialog.table.rowCount() == baseline_history + 1
                    assert 'Most lapses' in dialog.details.text()
                    assert not dialog.grab().isNull()
                    button(dialog, 'Close').click()
                    visited.append('history')
                later(dialog, inspect_history)
            elif dialog.windowTitle() == 'Review mistakes':
                def review():
                    content = dialog.findChild(QTextBrowser).toPlainText()
                    assert 'Your answer: Unanswered' in content and '4 / 8' in content, content
                    visited.append('review')
                    button(dialog, 'Back to results').click()
                later(dialog, review)
            return original_exec(dialog)

        class DrivenExam(real_exam_dialog):
            def exec(self):
                def take_exam():
                    assert self.accent == 'Teal'
                    selected = [question.card_id for question in self.session.questions]
                    if attempts:
                        assert selected == attempts[0]
                        assert not self.session.responses and not self.revealed and self.index == 0
                        attempts.append(selected)
                        button(self, 'Finish practice').click()
                        self.confirmation.button(QMessageBox.StandardButton.Yes).click()
                        visited.append('retry')
                        return
                    attempts.append(selected)
                    assert button(self, 'Skip question').isVisible()
                    button(self, 'Reveal answer').click()
                    button(self, 'Correct').click()
                    self.question_links[1].click()
                    order = self.session.questions[1].options
                    cards = self.scroll.widget().findChildren(AnswerCard)
                    choice = cards[order.index('5')]
                    QTest.mouseClick(choice, Qt.MouseButton.LeftButton, pos=choice.rect().center())
                    assert choice.isChecked()
                    assert 1 not in self.session.responses
                    button(self, 'Verify answer').click()
                    self.question_links[2].click()
                    options = self.scroll.widget().findChildren(AnswerCard)
                    assert len(options) == 2
                    assert not any(option.property('binary') for option in options)
                    assert options[1].y() > options[0].geometry().bottom() + 1
                    for option in options:
                        option.click()
                    self.question_links[3].click()
                    binary = self.scroll.widget().findChildren(AnswerCard)
                    assert all(option.property('binary') for option in binary)
                    assert binary[0].y() == binary[1].y()
                    next(option for option in binary if option.accessibleName() == 'True').click()
                    button(self, 'Verify answer').click()
                    assert self.session.results()['passed']
                    self.question_links[1].click()
                    assert self.session.questions[1].options == order
                    verified = self.scroll.widget().findChildren(AnswerCard)[order.index('5')]
                    assert verified.isChecked() and not verified.isEnabled()
                    assert verified.property('result') == 'correct'
                    assert self.question_links[1].property('current')
                    assert self.question_links[1].property('grade') == 'correct'
                    self.question_links[2].click()
                    button(self, 'Clear answer').click()
                    assert self.session.results()['unanswered'] == 1
                    button(self, 'Finish practice').click()
                    self.started_at = time.monotonic() - 1122
                    if needs_mapping:
                        self.confirmation.button(QMessageBox.StandardButton.Yes).click()
                    else:
                        self.deadline = self.started_at + 1122
                        self.tick()
                        assert self.confirmation is None
                    visited.append('exam')
                later(self, take_exam)
                return original_exec(self)

        with patch.object(QDialog, 'exec', route), patch.object(desktop, 'ExamDialog', DrivenExam):
            action.trigger()
        for event in visited:
            if isinstance(event, BaseException):
                raise event
        expected = ['review', 'history', 'summary', 'exam', 'summary', 'retry']
        if needs_mapping:
            expected.insert(0, 'mapping')
        assert visited == expected, visited
        recorded = history.attempts(deck_id)
        assert len(recorded) == baseline_history + 2
        assert [attempt.correct for attempt in recorded[-2:]] == [3, 0]
        assert [attempt.passed for attempt in recorded[-2:]] == [True, False]
        assert recorded[-2].elapsed == 1122
        assert all(attempt.mode == 'practice' and attempt.total == 4 for attempt in recorded[-2:])
        assert recorded[-2].rules['count'] == 24
        assert MappingStore(manager.profileFolder()).get(custom_id) == MAPPING
        settings = ExamSettings(manager.profileFolder())
        assert settings.accent == 'Teal' and 'Sample exam' in settings.presets
        assert settings.presets['Sample exam']['question_order'] == 'most_lapses'
        assert 'mode' not in settings.presets['Sample exam']
        deck_id = window.col.decks.id(DECK)
        assert settings.deck_rules(deck_id)['mode'] == 'practice'
        assert settings.deck_rules(deck_id)['count'] == 24

        def start_strict(dialog):
            def configure():
                selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
                selectors['Deck'].setCurrentText(DECK)
                if needs_mapping:
                    button(dialog, 'Exam').click()
                    count = next(spin for spin in dialog.findChildren(QSpinBox) if spin.accessibleName() == 'Questions')
                    mark = next(spin for spin in dialog.findChildren(QSpinBox) if spin.accessibleName() == 'Pass mark')
                    count.setValue(4)
                    units = selectors['Pass mark unit']
                    units.setCurrentIndex(units.findData('answers'))
                    assert mark.value() == 3
                    with patch.object(QInputDialog, 'getText', return_value=('Strict exam', True)):
                        button(dialog, 'Save preset…').click()
                    button(dialog, 'Practice').click()
                    selectors['Preset'].setCurrentText('No preset')
                selectors['Preset'].setCurrentText('Strict exam')
                assert button(dialog, 'Practice').isChecked()
                button(dialog, 'Exam').click()
                button(dialog, 'Start exam').click()
            later(dialog, configure)
            return original_exec(dialog)

        with patch.object(QDialog, 'exec', start_strict), patch.object(desktop, 'ExamDialog') as exam_class:
            exam_class.return_value.exec.return_value = QDialog.DialogCode.Rejected
            exam_class.return_value.requested_assessment = None
            action.trigger()
        for event in visited:
            if isinstance(event, BaseException):
                raise event
        exam_class.assert_called_once()
        assert exam_class.call_args.kwargs['strict'] is True
        assert exam_class.call_args.args[0].pass_mark_unit == 'answers'
        assert exam_class.call_args.args[0].required_correct == 3
        assert len(history.attempts(deck_id)) == baseline_history + 2

        strict_rules = ExamSettings(manager.profileFolder()).deck_rules(deck_id)
        assert strict_rules['mode'] == 'exam' and strict_rules['mark_unit'] == 'answers'

        def check_restoration(dialog, *, scoped=False):
            selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
            count = next(spin for spin in dialog.findChildren(QSpinBox) if spin.accessibleName() == 'Questions')
            mark = next(spin for spin in dialog.findChildren(QSpinBox) if spin.accessibleName() == 'Pass mark')
            units = selectors['Pass mark unit']
            if not scoped:
                decks = selectors['Deck']
                assert not button(dialog, 'Start practice').isEnabled()
                assert not any(b.text() == 'Choose several…' for b in dialog.findChildren(QPushButton))
                decks.setCurrentText(DECK)
            assert button(dialog, 'Exam').isChecked()
            assert count.value() == 4 and mark.value() == 3 and units.currentData() == 'answers'
            assert selectors['Preset'].currentData() is None
            if not scoped:
                decks.setCurrentText(DECK + '::Choices')
                assert button(dialog, 'Practice').isChecked()
                assert count.value() == 24 and mark.value() == 75 and units.currentData() == 'percent'
                decks.setCurrentText(DECK)
                assert button(dialog, 'Exam').isChecked() and count.value() == 4
            count.setValue(2)
            return QDialog.DialogCode.Rejected

        with patch.object(QDialog, 'exec', check_restoration):
            action.trigger()
        with patch.object(QDialog, 'exec', lambda dialog: check_restoration(dialog, scoped=True)):
            desktop.start(initial_deck_id=deck_id)
        assert ExamSettings(manager.profileFolder()).deck_rules(deck_id) == strict_rules

        def inspect_setup(dialog):
            assert dialog.windowTitle() == 'Assessment setup'
            dialog.show()
            app.processEvents()
            label = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Current deck')
            assert label.heightForWidth(label.width()) > label.fontMetrics().height()
            assert label.height() >= label.heightForWidth(label.width()), (label.height(), label.heightForWidth(label.width()))
            assert not button(dialog, 'Start practice').styleSheet()
            assert button(dialog, 'Start practice').isDefault()
            assert button(dialog, 'Cancel').objectName() != 'secondary'
            # A larger viewport must not distribute surplus height between the
            # Recall only checkbox, its explanatory hint, and the next rule.
            dialog.resize(650, 760)
            app.processEvents()
            recall = next(box for box in dialog.findChildren(QCheckBox) if box.text() == 'Recall only')
            hint = next(label for label in dialog.findChildren(QLabel)
                        if label.text() == 'Hide answer options and recall the answer yourself.')
            require_all = next(box for box in dialog.findChildren(QCheckBox) if box.text() == 'Require all answers')
            gap = lambda above, below: (below.mapTo(dialog, below.rect().topLeft()).y()
                                        - above.mapTo(dialog, above.rect().bottomLeft()).y() - 1)
            assert 0 <= gap(recall, hint) <= 6, gap(recall, hint)
            assert 0 <= gap(hint, require_all) <= 16, gap(hint, require_all)
            return QDialog.DialogCode.Rejected

        long_deck = SimpleNamespace(id=-123, name='Testprep.UK::Practice Tests::Life in the UK Mock Exams::Practice Test Number 09 · Additional questions for revision')
        deck_names = window.col.decks.all_names_and_ids()
        with patch.object(window.col.decks, 'all_names_and_ids', return_value=[*deck_names, long_deck]), patch.object(QDialog, 'exec', inspect_setup):
            desktop.start(initial_deck_id=long_deck.id)

        def inspect_mapping_action(dialog):
            selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
            selectors['Deck'].setCurrentText(DECK)
            with patch.object(QInputDialog, 'getItem', return_value=('Exam Mode Custom Choices', True)), patch.object(desktop, 'edit_mapping', return_value=MAPPING) as edit:
                button(dialog, 'Review field mapping…').click()
                assert edit.call_args.args[1].mid == custom_id
                assert edit.call_args.args[2] == MAPPING
            return QDialog.DialogCode.Rejected

        with patch.object(QDialog, 'exec', inspect_mapping_action):
            action.trigger()

        recall = Question(1, 'Recall prompt', ('Recall answer',))
        options = tuple(str(index) for index in range(1, 11))
        choice = Question(2, 'Choose the tenth option', ('10',), options, (9,))
        questions = [recall, choice] + [recall] * 23
        session = Session(questions, len(questions), random_order=False)
        exam = desktop.ExamDialog(session, 0, window.col.media.dir(), require_all=True)
        exam.show()
        exam.activateWindow()
        app.processEvents()

        def check_question_grid(columns):
            first = exam.question_links[0].geometry()
            last_in_row = exam.question_links[columns - 1].geometry()
            next_row = exam.question_links[columns].geometry()
            grid_width = exam.question_grid.parentWidget().width()
            assert first.left() == 0 and last_in_row.right() == grid_width - 1
            assert abs(last_in_row.width() - first.width()) <= 1
            assert next_row.top() - first.bottom() - 1 == exam.LINK_SPACING, (first, next_row)

        check_question_grid(12)
        exam.resize(1800, 720)
        app.processEvents()
        assert exam.content.width() == exam.MAX_CONTENT_WIDTH
        assert abs(exam.content.geometry().center().x() - exam.contentsRect().center().x()) <= 1
        assert exam.progress.width() == exam.scroll.width() == exam.content.width()
        assert exam.question_grid.parentWidget().width() == exam.content.width()
        check_question_grid(12)
        exam.resize(480, 720)
        app.processEvents()
        check_question_grid(7)
        assert exam.content.width() == exam.width() - 48
        exam.resize(780, 720)
        app.processEvents()
        check_question_grid(12)

        def key(code, widget=None):
            QTest.keyClick(widget or app.focusWidget() or exam, code)
            app.processEvents()

        exam.previous.setFocus()
        key(Qt.Key.Key_Return)
        assert exam.revealed == {0} and not exam.next.isEnabled() and not exam.submit.isEnabled()
        exam.assessment[True].setFocus()
        key(Qt.Key.Key_2)
        assert session.responses[0] is True and exam.question_links[0].property('grade') == 'correct'
        assert exam.index == 1 and not exam.next.isEnabled()
        exam.jump(0)
        assert not exam.assessment[True].isVisible() and exam.next.isVisible()
        key(Qt.Key.Key_1)
        assert session.responses[0] is True
        key(Qt.Key.Key_Return)
        assert exam.index == 1 and not exam.next.isEnabled()
        key(Qt.Key.Key_0)
        assert 1 not in session.responses and exam.next.text() == 'Verify answer'
        key(Qt.Key.Key_Return)
        assert session.responses[1] == (9,) and exam.next.isEnabled()
        exam.position.setFocus()
        exam.position.selectAll()
        key(Qt.Key.Key_2)
        key(Qt.Key.Key_5)
        key(Qt.Key.Key_Return)
        assert exam.index == 24 and exam.revealed == {0}
        exam.confirm_finish()
        assert exam.confirmation is None
        exam.reject()
        exam.deleteLater()
        check_binary_layout(desktop, app, window.col.media.dir())
        check_practice_feedback(desktop, app, window.col.media.dir(), recall, choice)
        child_id = window.col.decks.id(DECK + '::Choices')
        baseline_child = len(history.attempts(child_id))
        def record_strict(session, elapsed):
            history.record(child_id, DECK + '::Choices', 'exam', session, elapsed, {'minutes': 1, 'count': 3})
        check_open_answer_flow(desktop, app, window.col.media.dir(), recall)
        check_hint_flow(desktop, app, window.col.media.dir())
        check_generated_flow(desktop, app, window.col.media.dir())
        check_strict_exam(desktop, app, window.col.media.dir(), recall, choice, record_attempt=record_strict)
        child_attempts = history.attempts(child_id)
        assert len(child_attempts) == baseline_child + 2
        assert [attempt.correct for attempt in child_attempts[-2:]] == [2, 1]
        assert [attempt.unanswered for attempt in child_attempts[-2:]] == [0, 2]
        assert all(attempt.mode == 'exam' for attempt in child_attempts[-2:])

        history_action, = [action for action in exam_menu.actions() if action.text() == 'Assessment history…']
        def test_history_menu(dialog):
            assert dialog.windowTitle() == 'Assessment history'
            counts = history.deck_counts()
            assert set(counts).issubset({dialog.deck.itemData(i) for i in range(dialog.deck.count())})
            for i in range(dialog.deck.count()):
                scope = dialog.scopes[dialog.deck.itemData(i)]
                assert dialog.deck.itemText(i).endswith(f' ({sum(counts[key] for key in scope.deck_ids)})')
            assert [card.attempt.id for card in dialog.recent_cards] == [attempt.id for attempt in history.recent_attempts()]
            for card in dialog.recent_cards:
                card.click()
                assert dialog.deck.currentData() == card.attempt.deck_id
                assert dialog.mode.currentData() == card.attempt.mode
                assert dialog.rows[dialog.table.currentRow()].id == card.attempt.id
                assert card.isChecked()
            dialog.deck.setCurrentIndex(dialog.deck.findData(child_id))
            dialog.mode.setCurrentIndex(dialog.mode.findData(None))
            assert [dialog.mode.itemText(i) for i in range(dialog.mode.count())] == [
                f'All modes ({baseline_child + 2})', 'Practice (0)', f'Exam ({baseline_child + 2})',
            ]
            assert dialog.table.rowCount() == baseline_child + 2
            assert dialog.table.item(0, 2).text() == 'Exam'
            assert dialog.table.isColumnHidden(1)
            dialog.mode.setCurrentIndex(dialog.mode.findData('practice'))
            assert dialog.table.rowCount() == 0
            dialog.deck.setCurrentIndex(dialog.deck.findData(deck_id))
            assert dialog.table.rowCount() == baseline_history + 2
            assert [dialog.mode.itemText(i) for i in range(dialog.mode.count())] == [
                f'All modes ({baseline_history + baseline_child + 4})',
                f'Practice ({baseline_history + 2})', f'Exam ({baseline_child + 2})',
            ]
            assert dialog.mode.currentData() == 'practice'
            assert not dialog.table.isColumnHidden(1)
            dialog.mode.setCurrentIndex(dialog.mode.findData(None))
            assert dialog.table.rowCount() == baseline_history + baseline_child + 4
            assert dialog.metrics['count'].text() == str(dialog.table.rowCount())
            assert dialog.deck.currentText().endswith(f' ({baseline_history + baseline_child + 4})')
            assert {dialog.table.item(i, 1).text() for i in range(dialog.table.rowCount())} == {DECK, 'Choices'}
            assert dialog.chart.attempts == history.attempts_for_decks([deck_id, child_id])
            dialog.mode.setCurrentIndex(dialog.mode.findData('exam'))
            assert dialog.table.rowCount() == baseline_child + 2
            dialog.show()
            app.processEvents()
            assert not dialog.grab().isNull()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', test_history_menu):
            history_action.trigger()

        # Starting from history must open setup both from the Tools menu and
        # from a completed assessment's results, without nesting active exams.
        transitions = []
        def start_from_history(dialog):
            title = dialog.windowTitle()
            if title == 'Assessment history':
                first = not transitions
                transitions.append('history')
                dialog.deck.setCurrentIndex(dialog.deck.findData(child_id if first else deck_id))
                dialog.mode.setCurrentIndex(dialog.mode.findData('exam' if first else 'practice'))
                assert dialog.start_button.isEnabled()
                dialog.start_button.click()
            elif title == 'Assessment setup':
                transitioning = 'results' in transitions
                transitions.append('setup')
                label = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Current deck')
                assert label.text() == (DECK if transitioning else DECK + '::Choices')
                assert button(dialog, 'Practice' if transitioning else 'Exam').isChecked()
                if transitioning:
                    dialog.reject()
                else:
                    next(box for box in dialog.findChildren(QSpinBox) if box.accessibleName() == 'Questions').setValue(1)
                    dialog.accept()
            elif isinstance(dialog, desktop.ExamDialog):
                transitions.append('exam')
                dialog.finish(submitted=True)
            elif title == 'Assessment results':
                transitions.append('results')
                button(dialog, 'View history').click()
            else:
                raise AssertionError(title)
            return dialog.result()

        # Keep the child deck's default settings intact for a second smoke run.
        with patch.object(QDialog, 'exec', start_from_history), patch.object(ExamSettings, 'remember_deck'):
            history_action.trigger()
        assert transitions == ['history', 'setup', 'exam', 'results', 'history', 'setup'], transitions
        assert not desktop._assessment_active
        check_complex_bank(action, desktop, window, app)
        check_pending_sessions(desktop, window, app)
        check_exclusions(desktop, window, app)
        check_preferences(desktop, window, app)
        check_custom_order(desktop, window, app)
        after = {table: window.col.db.all(f'SELECT * FROM {table}') for table in tables}
        assert before == after, [table for table in tables if before[table] != after[table]]
        check_card_actions(desktop, window, app)
        check_audio(desktop, window, app)
        app.processEvents()
    finally:
        window.col.close()
        aqt.mw = None


def check_custom_order(desktop, window, app):
    from anki_exam_mode.rule_controls import OrderDirection
    from anki_exam_mode.settings import ExamSettings

    collection = window.col
    deck_id = collection.decks.id(DECK)
    settings = ExamSettings(window.pm.profileFolder())
    initial = settings.deck_rules(deck_id)
    visited = []
    exam_class = desktop.ExamDialog

    def run(order):
        def setup(dialog):
            dialog.show()
            app.processEvents()
            selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
            selectors['Deck'].setCurrentText(DECK)
            order_box, field_box = selectors['Question order'], selectors['Order field']
            direction = dialog.findChild(OrderDirection)
            order_box.setCurrentIndex(order_box.findData(order))
            app.processEvents()
            assert direction.isVisible()
            assert field_box.isVisible() == (order == 'custom_field')
            assert field_box.findData('Front') >= 0 and field_box.findData('Choice 1') >= 0
            assert abs(order_box.geometry().center().y() - direction.geometry().center().y()) <= 2
            if order == 'custom_field':
                assert abs(order_box.geometry().center().y() - field_box.geometry().center().y()) <= 2
                assert order_box.geometry().right() < field_box.geometry().left()
                assert field_box.geometry().right() < direction.geometry().left()
                field_box.setCurrentIndex(field_box.findData('Choice 1'))
            direction.buttons['desc'].click()
            next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Practice').click()
            dialog.findChild(QSpinBox).setValue(4)
            dialog.accept()
            return dialog.result()

        class OrderedExam(exam_class):
            def exec(self):
                assert not self.strict
                assert self.pending.rules['question_order'] == order
                assert self.pending.rules['order_direction'] == 'desc'
                questions = self.session.questions
                if order == 'custom_field':
                    assert self.pending.rules['order_field'] == 'Choice 1'
                    assert questions[0].prompt == 'Edinburgh is the capital of Scotland.'
                    assert questions[-1].prompt == 'Which planet is known as the Red Planet?'
                else:
                    cards = [collection.get_card(question.card_id) for question in questions]
                    actual = [card.due if card.type == 0 else card.original_position for card in cards]
                    ranked = [position for position in actual if position is not None]
                    assert ranked == sorted(ranked, reverse=True)
                    assert actual == ranked + [None] * (len(actual) - len(ranked))
                visited.append(order)
                self.checkpoint_timer.stop()
                self.timer.stop()
                self.pending_store.discard(self.pending.token)
                self.pending_ready = False
                return QDialog.DialogCode.Rejected

        with patch.object(QDialog, 'exec', setup), patch.object(desktop, 'ExamDialog', OrderedExam):
            desktop.start()

    try:
        run('custom_field')
        run('card_position')
        assert visited == ['custom_field', 'card_position']
    finally:
        ExamSettings(window.pm.profileFolder()).remember_deck(deck_id, initial)


def check_preferences(desktop, window, app):
    from anki_exam_mode.preferences_dialog import PresetEditor, PresetManager, SettingsDialog
    from anki_exam_mode.settings import ExamSettings

    profile = window.pm.profileFolder()
    settings = ExamSettings(profile)
    original = dict(settings.data)
    manager = PresetManager(window, settings)
    dialogs = [manager]

    def select(name):
        for row in range(manager.list.count()):
            if manager.list.item(row).data(Qt.ItemDataRole.UserRole) == name:
                manager.list.setCurrentRow(row)
                assert manager.selected_name() == name
                return
        raise AssertionError(name)

    try:
        manager.show()
        app.processEvents()

        def create(editor):
            editor.name.setText('Managed test')
            editor.rules['count'].setValue(15)
            editor.rules['mark'].setValue(70)
            editor.save()
            return editor.result()

        with patch.object(PresetEditor, 'exec', create):
            manager.new_button.click()
        assert settings.presets['Managed test']['count'] == 15
        assert manager.selected_name() == 'Managed test'
        assert not any(button.text() == 'Set as default' for button in manager.findChildren(QPushButton))
        with patch.object(QInputDialog, 'getText', return_value=('Managed renamed', True)):
            manager.rename_button.click()
        assert 'Managed test' not in settings.presets

        def edit(editor):
            assert editor.name.isReadOnly()
            editor.rules['minutes'].setValue(8)
            editor.save()
            return editor.result()

        with patch.object(PresetEditor, 'exec', edit):
            manager.edit_button.click()
        assert settings.presets['Managed renamed']['minutes'] == 8
        with patch.object(QInputDialog, 'getText', return_value=('Managed copy', True)):
            manager.duplicate_button.click()
        assert settings.presets['Managed copy'] == settings.presets['Managed renamed']
        assert manager.selected_name() == 'Managed copy'
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            manager.delete_button.click()
        assert 'Managed copy' not in settings.presets

        # Save preferences with an Exam default and a Practice deck snapshot.
        deck_id = window.col.decks.id(DECK)
        child_id = window.col.decks.id(DECK + '::Choices')
        deck_rules = dict(settings.data.get('deck_rules', {}))
        deck_rules.pop(str(child_id), None)
        deck_rules[str(deck_id)] = {'count': 4, 'mark_unit': 'answers', 'mark': 3, 'mode': 'practice'}
        settings.save(deck_rules=deck_rules)
        prefs = SettingsDialog(window, settings)
        dialogs.append(prefs)
        prefs.mode.setCurrentIndex(prefs.mode.findData('exam'))
        prefs.rules['count'].setValue(15)
        prefs.save()
        assert prefs.result() == QDialog.DialogCode.Accepted

        def inspect_setup(did, count, mode, preset_name):
            def inspect(dialog):
                assert dialog.windowTitle() == 'Assessment setup'
                inputs = {widget.accessibleName(): widget for widget in dialog.findChildren(QSpinBox)}
                combos = {widget.accessibleName(): widget for widget in dialog.findChildren(QComboBox)}
                assert inputs['Questions'].value() == count
                assert next(button for button in dialog.findChildren(QPushButton) if button.text() == mode).isChecked()
                assert combos['Preset'].currentData() == preset_name
                assert combos['Preset'].currentText() == 'No preset'
                assert not any(button.text() == 'Delete preset' or button.accessibleName().endswith(' accent')
                               for button in dialog.findChildren(QPushButton))
                return QDialog.DialogCode.Rejected
            with patch.object(QDialog, 'exec', inspect):
                desktop.start(initial_deck_id=did)

        inspect_setup(deck_id, 4, 'Practice', None)
        inspect_setup(child_id, 15, 'Exam', None)
        from aqt.deckbrowser import DeckBrowser, DeckBrowserContent
        from anki_exam_mode.history import HistoryStore
        from anki_exam_mode.engine import Question, Session
        from anki_exam_mode.recent_assessments import SECTION_ID, RETRY_PREFIX, HISTORY_COMMAND, NEW_COMMAND
        history = HistoryStore(profile)
        original_attempt = history.record(deck_id, DECK, 'exam',
            Session([Question(1, 'Q', ('A',))], 1, pass_mark=60), 12,
            {'count': 20, 'minutes': 11, 'question_order': 'oldest_added', 'shuffle_options': False})
        browser = DeckBrowser.__new__(DeckBrowser)
        browser.mw = window
        content = DeckBrowserContent(tree='original tree', stats='original stats')
        desktop.add_recent_assessments(browser, content)
        assert content.tree == 'original tree' and content.stats.startswith('original stats')
        assert SECTION_ID in content.stats and f'{RETRY_PREFIX}{original_attempt}' in content.stats
        assert HISTORY_COMMAND in content.stats and NEW_COMMAND in content.stats
        original_markup = content.stats
        desktop.add_recent_assessments(browser, content)
        assert content.stats == original_markup

        def retry_direct(dialog):
            assert isinstance(dialog, desktop.ExamDialog), dialog.windowTitle()
            assert dialog.title == DECK
            assert dialog.strict
            assert dialog.session.pass_mark == 60
            assert dialog.deadline - dialog.started_at == 11 * 60
            assert dialog.pending.rules['count'] == 20
            assert dialog.pending.rules['question_order'] == 'oldest_added'
            assert not dialog.pending.rules['shuffle_options']
            assert not dialog.session.responses
            assert dialog.exit_attempt(discard=True)
            return dialog.result()

        with patch.object(QDialog, 'exec', retry_direct), patch.object(ExamSettings, 'remember_deck'):
            assert desktop.recent_assessment_message((False, None), f'{RETRY_PREFIX}{original_attempt}', browser) == (True, None)
        practice_attempt = history.record(deck_id, DECK, 'practice',
            Session([Question(1, 'Q', ('A',))], 1, pass_mark=75), 12,
            {'count': 2, 'minutes': 0, 'question_order': 'random', 'require_all': True})
        from anki_exam_mode.pending import PendingStore
        pending_store = PendingStore(profile)

        def retry_practice(dialog):
            assert isinstance(dialog, desktop.ExamDialog), dialog.windowTitle()
            assert not dialog.strict and dialog.require_all
            assert dialog.deadline is None
            assert len(dialog.session.questions) == 2
            assert dialog.session.pass_mark == 75
            assert dialog.exit_attempt()
            return dialog.result()

        with patch.object(QDialog, 'exec', retry_practice), patch.object(ExamSettings, 'remember_deck'):
            desktop.recent_assessment_message((False, None), f'{RETRY_PREFIX}{practice_attempt}', browser)
        saved = pending_store.sessions(deck_id)['practice']
        assert saved.answered == 0 and not saved.has_progress
        # An empty saved session can be replaced without showing a confirmation.
        with patch.object(QDialog, 'exec', retry_practice), patch.object(ExamSettings, 'remember_deck'), \
                patch.object(QMessageBox, 'exec', side_effect=AssertionError('Unexpected replacement confirmation')):
            desktop.recent_assessment_message((False, None), f'{RETRY_PREFIX}{practice_attempt}', browser)
        replacement = pending_store.sessions(deck_id)['practice']
        assert replacement.token != saved.token
        # A draft does not count as an answer but still needs protection.
        pending_store.save(replacement, {**replacement.state, 'practice_drafts': {'0': 'Draft answer'}})
        saved = pending_store.sessions(deck_id)['practice']
        assert saved.answered == 0 and saved.has_progress
        # A direct retry must still protect any unfinished session of that mode.
        def cancel_replacement(box):
            assert 'You have an unfinished practice' in box.text(), box.text()
            return QMessageBox.StandardButton.Cancel

        with patch.object(QMessageBox, 'exec', cancel_replacement), patch.object(desktop, 'ExamDialog') as exam_class:
            desktop.recent_assessment_message((False, None), f'{RETRY_PREFIX}{practice_attempt}', browser)
            exam_class.assert_not_called()
        assert pending_store.sessions(deck_id)['practice'].token == saved.token
        pending_store.discard(saved.token)
        with patch.object(desktop, 'start') as start_mock, patch.object(desktop, 'show_history') as history_mock:
            desktop.recent_assessment_message((False, None), NEW_COMMAND, browser)
            start_mock.assert_called_once_with()
            desktop.recent_assessment_message((False, None), HISTORY_COMMAND, browser)
            history_mock.assert_called_once_with()
        with patch.object(window, 'state', 'deckBrowser', create=True), patch.object(window, 'deckBrowser', browser, create=True), patch.object(browser, 'refresh') as refresh:
            desktop.refresh_recent_assessments()
            refresh.assert_called_once_with()


        prefs = SettingsDialog(window, ExamSettings(profile))
        dialogs.append(prefs)
        prefs.remember.setChecked(False)
        prefs.show_recent.setChecked(False)
        prefs.save()
        hidden = DeckBrowserContent(tree='original tree', stats='original stats')
        desktop.add_recent_assessments(browser, hidden)
        assert hidden.stats == 'original stats'
        # Do not leave synthetic attempts behind for the second smoke run.
        with history._connect() as connection:
            connection.execute('DELETE FROM attempts WHERE id IN (?, ?)', (original_attempt, practice_attempt))
        inspect_setup(deck_id, 15, 'Exam', None)

        # Changing global defaults does not overwrite remembered settings.
        prefs = SettingsDialog(window, ExamSettings(profile))
        dialogs.append(prefs)
        prefs.rules['count'].setValue(9)
        prefs.mode.setCurrentIndex(prefs.mode.findData('practice'))
        prefs.save()
        inspect_setup(deck_id, 9, 'Practice', None)
        assert ExamSettings(profile).deck_rules(deck_id)['count'] == 4

        # Cancel changes to appearance and behavior without committing.
        prefs = SettingsDialog(window, ExamSettings(profile))
        dialogs.append(prefs)
        next(swatch for swatch in prefs.accent.buttons() if swatch.toolTip() == 'Pink').click()
        prefs.remember.setChecked(True)
        prefs.reject()
        assert ExamSettings(profile).accent == original['accent']
        assert not ExamSettings(profile).remember_deck_enabled
    finally:
        settings.data = {}
        settings.save(**original)
        for dialog in dialogs:
            dialog.deleteLater()


def check_exclusions(desktop, window, app):
    from anki_exam_mode.exclusion_dialog import ExclusionController, ExclusionsDialog
    from anki_exam_mode.engine import Question, Session
    from anki_exam_mode.mappings import MappingStore, known_mapping
    from anki_exam_mode.question_bank import load_questions
    from anki_exam_mode.results import ResultsDialog
    from anki_exam_mode.pending import PendingStore

    controller = ExclusionController(window)
    col = window.col
    deck_id = col.decks.id(DECK)
    child = col.decks.id(DECK + '::Choices')
    mappings = MappingStore(window.pm.profileFolder())
    questions, _ = load_questions(col, [deck_id, child], lambda note:
                                  mappings.get(note.mid) or known_mapping(list(note.keys())))
    assert len(questions) == 4
    first, second = questions[:2]
    assert first.note_id and second.note_id
    original = Session(questions, 4, random_order=False)
    practice = desktop.ExamDialog(original, 0, col.media.dir(), exclusions=controller)
    exam = desktop.ExamDialog(Session(questions, 4, random_order=False), 0, col.media.dir(),
                              strict=True, exclusions=controller)
    dialogs = [practice, exam]
    store = controller.store
    original_rules = desktop.ExamSettings(window.pm.profileFolder()).deck_rules(deck_id)
    try:
        practice.show()
        app.processEvents()
        assert practice.exclude_button.isVisible()
        assert practice.exclude_button.text() == 'Exclude'
        assert practice.edit_card_button.geometry().center().y() == practice.flag_button.geometry().center().y()
        assert practice.exclude_button.geometry().center().y() == practice.flag_button.geometry().center().y()
        assert practice.exclude_button.geometry().left() > practice.flag_button.geometry().right()
        practice.exclude_button.click()
        assert first.note_id in store.ids()
        assert practice.exclude_button.text() == 'Restore'
        practice.exclude_button.click()
        assert first.note_id not in store.ids()
        assert practice.exclude_button.text() == 'Exclude'
        practice.exclude_button.click()
        assert len(practice.session.questions) == 4
        assert exam.exclude_button.isHidden()
        assert len(exam.session.questions) == 4

        # The Browser menu operates on note IDs in bulk.
        fake_browser = SimpleNamespace(selected_notes=lambda: [first.note_id, second.note_id])
        menu = QMenu()
        desktop.browser_exclusion_actions(fake_browser, menu)
        actions = menu.actions()[0].menu().actions()
        assert actions[0].text() == 'Exclude from exams'
        actions[0].trigger()
        assert store.ids() == {first.note_id, second.note_id}

        # The management window can filter/search and restore a selected note.
        management = ExclusionsDialog(window, controller, 'Blue', deck_id=deck_id)
        dialogs.append(management)
        assert management.table.rowCount() == 2
        management.search.setText('zzzzzz')
        assert management.table.rowCount() == 0
        management.search.clear()
        assert management.table.rowCount() == 2
        for row in range(2):
            if management.table.item(row, 0).data(Qt.ItemDataRole.UserRole) == second.note_id:
                management.table.selectRow(row)
                break
        assert management.restore.isEnabled()
        management.restore.click()
        assert store.ids() == {first.note_id}
        assert management.table.rowCount() == 1

        # Setup displays the separate exclusion count and new strict sessions omit
        # it before sampling; practice retains the same note.
        def run_setup(strict):
            def setup_route(dialog):
                assert dialog.windowTitle() == 'Assessment setup'
                dialog.show()
                app.processEvents()
                next(button for button in dialog.findChildren(QPushButton)
                     if button.text() == ('Exam' if strict else 'Practice')).click()
                summary = next(label for label in dialog.findChildren(QLabel)
                               if label.accessibleName() == 'Question bank summary')
                assert summary.text() == f'{3 if strict else 4} available questions', summary.text()
                next(button for button in dialog.findChildren(QPushButton)
                     if button.text() == ('Start exam' if strict else 'Start practice')).click()
                return dialog.result()

            def check_session(dialog):
                dialogs.append(dialog)
                ids = {q.note_id for q in dialog.session.questions}
                assert (first.note_id in ids) is not strict
                assert len(ids) == (3 if strict else 4)
                dialog.timer.stop()
                dialog.checkpoint_timer.stop()
                dialog.pending_store.discard(dialog.pending.token)
                dialog.pending_ready = False
                return QDialog.DialogCode.Rejected

            with patch.object(QDialog, 'exec', setup_route), patch.object(desktop.ExamDialog, 'exec', check_session):
                desktop.start(initial_deck_id=deck_id)

        # Use percentage pass mark so excluding a question cannot invalidate the setup.
        desktop.ExamSettings(window.pm.profileFolder()).remember_deck(
            deck_id, {**original_rules, 'mark_unit': 'percent', 'mark': 75})
        run_setup(True)
        run_setup(False)

        # Results review may exclude any question, including correctly answered
        # ones, without changing the score of this completed attempt.
        original.responses[0] = True if not first.options else first.correct_indices
        before = original.results()
        result = ResultsDialog(window, original, DECK, 5, QUrl.fromLocalFile(col.media.dir() + '/'),
                               exclusions=controller)
        dialogs.append(result)

        def review_route(dialog):
            checkbox = next(widget for widget in dialog.findChildren(QCheckBox)
                            if widget.text() == 'Show all questions')
            checkbox.setChecked(True)
            content = dialog.findChild(QTextBrowser)
            assert 'Excluded from exams' in content.toPlainText()
            content.anchorClicked.emit(QUrl('exam-exclusion:0'))
            assert first.note_id not in store.ids()
            content.anchorClicked.emit(QUrl('exam-exclusion:1'))
            assert second.note_id in store.ids()
            assert original.results() == before
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', review_route):
            result.review_mistakes()
    finally:
        store.restore(store.ids())
        for dialog in dialogs:
            if not sip.isdeleted(dialog):
                if isinstance(dialog, desktop.ExamDialog):
                    dialog.timer.stop()
                    dialog.checkpoint_timer.stop()
                    dialog.pending_ready = False
                dialog.deleteLater()
        for pending in PendingStore(window.pm.profileFolder()).sessions(deck_id).values():
            PendingStore(window.pm.profileFolder()).discard(pending.token)
        desktop.ExamSettings(window.pm.profileFolder()).remember_deck(deck_id, original_rules)


def check_pending_sessions(desktop, window, app):
    from anki_exam_mode.engine import Question, Session
    from anki_exam_mode.pending import PendingSession, PendingStore
    from anki_exam_mode.history import HistoryStore
    from anki_exam_mode.settings import DEFAULT_RULES, ExamSettings
    from anki_exam_mode.results import OpenAnswerReviewDialog

    profile = window.pm.profileFolder()
    store = PendingStore(profile)
    history = HistoryStore(profile)
    deck_id = window.col.decks.id(BANK)
    ids = window.col.db.list('SELECT id FROM cards ORDER BY id LIMIT 3')
    questions = [
        Question(ids[0], 'Choice', ('B',), ('B', 'A'), (0,)),
        Question(ids[1], 'Open', ('Answer',)),
        Question(ids[2], 'Another open', ('Second',)),
    ]
    rules = {**DEFAULT_RULES, 'minutes': 5, 'count': 3, 'shuffle_options': False}
    before = len(history.attempts(deck_id))
    original_rules = ExamSettings(profile).deck_rules(deck_id)
    dialogs = []

    def new(mode):
        session = Session(questions, 3, random_order=False)
        pending = PendingSession.new(deck_id, mode, rules, session)
        dialog = desktop.ExamDialog(session, 5, window.col.media.dir(), strict=mode == 'exam',
                                    pending_store=store, pending=pending)
        dialogs.append(dialog)
        return dialog

    def leave(dialog, label):
        def click():
            box = dialog.findChild(QMessageBox)
            assert box is not None
            next(button for button in box.buttons() if button.text() == label).click()
        QTimer.singleShot(0, click)
        dialog.reject()

    try:
        practice = new('practice')
        practice.show()
        practice.select_option(0)
        assert store.sessions(deck_id)['practice'].state['choice_drafts'] == {'0': [0]}
        practice.advance()
        practice.jump(1)
        practice.reveal()
        leave(practice, 'Save & exit')
        saved_practice = store.sessions(deck_id)['practice']
        assert saved_practice.state['revealed'] == [1]
        assert saved_practice.restore().responses == {0: (0,)}

        exam = new('exam')
        exam.show()
        exam.select_option(0)
        exam.advance()
        exam.answer_input.setPlainText('Answer')
        exam.advance()
        exam.answer_input.setPlainText('Draft')
        exam.started_at -= 31
        exam.deadline -= 31
        leave(exam, 'Save & exit')
        saved_exam = store.sessions(deck_id)['exam']
        assert saved_exam.state['index'] == 2
        assert saved_exam.state['open_responses'] == {'1': 'Answer'}
        assert saved_exam.state['open_draft'] == 'Draft'
        assert 30 <= saved_exam.state['elapsed'] < 40
        assert len(history.attempts(deck_id)) == before
        assert store.sessions(deck_id)['practice'].token == saved_practice.token

        # Resume via the actual setup's second-mode button, not the current mode.
        def setup_route(dialog):
            assert dialog.windowTitle() == 'Assessment setup'
            dialog.show()
            app.processEvents()
            buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
            buttons['Practice'].click()
            assert buttons['Resume practice'].isVisible()
            assert buttons['Resume exam'].isVisible()
            assert any(button.text() == 'Start new practice' and button.isVisible() for button in dialog.findChildren(QPushButton))
            buttons['Resume exam'].click()
            return dialog.result()

        def resumed_exec(dialog):
            dialogs.append(dialog)
            assert dialog.strict and dialog.session.questions == questions
            assert dialog.session.responses == {0: (0,)}
            assert dialog.index == 2 and dialog.answer_input.toPlainText() == 'Draft'
            assert dialog.open_responses == {1: 'Answer'}
            assert 30 <= dialog.elapsed_seconds() < 40

            def interrupt_review(review):
                review.grade(True)
                # A close midway through review must retain grades and never
                # reopen the answering phase on resume.
                return QDialog.DialogCode.Rejected

            with patch.object(OpenAnswerReviewDialog, 'exec', interrupt_review):
                dialog.finish(submitted=True)
            return dialog.result()

        with patch.object(QDialog, 'exec', setup_route), patch.object(desktop.ExamDialog, 'exec', resumed_exec):
            desktop.start(initial_deck_id=deck_id)
        awaiting = store.sessions(deck_id)['exam']
        assert awaiting.state['reviewing']
        assert awaiting.state['review_grades'] == {'1': True}
        assert awaiting.state['open_responses'] == {'1': 'Answer', '2': 'Draft'}
        assert len(history.attempts(deck_id)) == before

        # A replacement confirmation cancelled from setup changes neither mode.
        def cancel_replace(dialog):
            if dialog.windowTitle() == 'Assessment setup':
                dialog.show()
                app.processEvents()
                next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Exam').click()
                next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Start new exam').click()
                return dialog.result()
            raise AssertionError(dialog.windowTitle())

        def cancel_box(box):
            assert 'unfinished exam' in box.text(), (box.windowTitle(), box.text())
            box.button(QMessageBox.StandardButton.Cancel).click()
            return box.result()

        with patch.object(QDialog, 'exec', cancel_replace), patch.object(QMessageBox, 'exec', cancel_box):
            desktop.start(initial_deck_id=deck_id)
        assert store.sessions(deck_id)['exam'].token == awaiting.token
        assert store.sessions(deck_id)['practice'].token == saved_practice.token

        # Finish the saved review without re-answering questions.
        resumed = desktop.ExamDialog(
            awaiting.restore(), 5, window.col.media.dir(), strict=True, pending_store=store,
            pending=awaiting, resuming=True,
            record_attempt=lambda session, elapsed: history.record(
                deck_id, BANK, 'exam', session, elapsed, rules, pending_token=awaiting.token),
        )
        dialogs.append(resumed)

        def finish_review(review):
            assert review.grades == {1: True}
            assert review.table.currentRow() == 1
            review.grade(False)
            review.complete_review()
            return review.result()

        with patch.object(OpenAnswerReviewDialog, 'exec', finish_review), patch.object(
            desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted
        ):
            resumed.finish()
        assert set(store.sessions(deck_id)) == {'practice'}
        assert len(history.attempts(deck_id)) == before + 1
        assert history.attempts(deck_id)[-1].correct == 2

        def setup_practice(dialog):
            next(button for button in dialog.findChildren(QPushButton) if button.text() == 'Resume practice').click()
            return dialog.result()

        visits = []
        def editor_roundtrip(dialog):
            visits.append(dialog)
            assert dialog.index == 1 and dialog.session.responses == {0: (0,)}
            assert dialog.revealed == {1}
            elapsed = dialog.elapsed_seconds()

            def edit(parent, collection, note_id):
                assert parent is dialog and collection is window.col
                assert note_id == window.col.get_card(ids[1]).nid
                assert not dialog.timer.isActive() and not dialog.checkpoint_timer.isActive()
                time.sleep(0.15)

            with patch.object(desktop, 'edit_note', side_effect=edit) as editor:
                dialog.edit_current_card()
                editor.assert_called_once()
            assert dialog.index == 1 and dialog.session.responses == {0: (0,)}
            assert dialog.revealed == {1}
            assert dialog.pending_ready and dialog.timer.isActive() and dialog.checkpoint_timer.isActive()
            assert abs(dialog.elapsed_seconds() - elapsed) < 0.12
            dialog.confirm_finish()
            assert '2 unanswered' in dialog.confirmation.text()
            next(button for button in dialog.confirmation.buttons() if button.text() == 'Save & exit').click()
            return dialog.result()

        with patch.object(QDialog, 'exec', setup_practice), patch.object(desktop.ExamDialog, 'exec', editor_roundtrip):
            desktop.start(initial_deck_id=deck_id)
        assert len(visits) == 1
        assert store.sessions(deck_id)['practice'].token == saved_practice.token
        assert len(history.attempts(deck_id)) == before + 1

        # Resume a verified practice answer and discard only that session.
        resumed_practice = desktop.ExamDialog(
            saved_practice.restore(), 5, window.col.media.dir(), pending_store=store,
            pending=saved_practice, resuming=True,
        )
        dialogs.append(resumed_practice)
        resumed_practice.show()
        assert resumed_practice.index == 1 and 1 in resumed_practice.revealed
        assert resumed_practice.session.responses == {0: (0,)}
        resumed_practice.confirm_finish()
        next(button for button in resumed_practice.confirmation.buttons() if button.text() == 'Discard progress').click()
        assert store.sessions(deck_id) == {}
        assert len(history.attempts(deck_id)) == before + 1

        # An incomplete submission can be cancelled, then finished with unanswered questions.
        incomplete = new('exam')
        incomplete.record_attempt = lambda session, elapsed: history.record(
            deck_id, BANK, 'exam', session, elapsed, rules, pending_token=incomplete.pending.token)
        incomplete.select_option(0)
        incomplete.confirm_finish()
        assert '2 unanswered' in incomplete.confirmation.text()
        incomplete.confirmation.button(QMessageBox.StandardButton.No).click()
        assert store.sessions(deck_id)['exam'].token == incomplete.pending.token
        assert not incomplete.finishing
        with patch.object(desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            incomplete.confirm_finish()
            incomplete.confirmation.button(QMessageBox.StandardButton.Yes).click()
        assert incomplete.session.results()['correct'] == 1
        assert incomplete.session.results()['unanswered'] == 2
        assert store.sessions(deck_id) == {}
        assert len(history.attempts(deck_id)) == before + 2
    finally:
        for dialog in dialogs:
            if not sip.isdeleted(dialog):
                dialog.timer.stop()
                dialog.checkpoint_timer.stop()
                dialog.pending_ready = False
                dialog.deleteLater()
        for pending in store.sessions(deck_id).values():
            store.discard(pending.token)
        ExamSettings(profile).remember_deck(deck_id, original_rules)


def check_card_actions(desktop, window, app):
    from anki_exam_mode import card_actions
    from anki_exam_mode.engine import Question, Session

    # The disposable window lacks Anki's task manager. Run the actual backend
    # flag mutation synchronously, with the same operation callback contract.
    col = window.col
    card_ids = col.db.list('SELECT id FROM cards ORDER BY id LIMIT 2')
    schedule_fields = 'type, queue, due, ivl, factor, reps, lapses, left, odue, odid'
    schedule_before = col.db.all(f'SELECT id, {schedule_fields} FROM cards ORDER BY id')
    notes_before = col.db.all('SELECT * FROM notes ORDER BY id')
    revlog_before = col.db.all('SELECT * FROM revlog ORDER BY id')
    original_flags = {cid: col.get_card(cid).user_flag() for cid in card_ids}
    questions = [
        Question(cid, 'Original question', ('Original answer',), ('Original answer', 'Other'), (0,))
        for cid in card_ids
    ]
    session = Session(questions, 2, random_order=False)
    exam = desktop.ExamDialog(session, 0, col.media.dir(), strict=True)
    practice = desktop.ExamDialog(Session(questions, 2, random_order=False), 0, col.media.dir())
    exam.show()
    exam.activateWindow()
    app.processEvents()

    class FlagOperation:
        def __init__(self, card_ids, flag, **kwargs):
            self.card_ids, self.flag = card_ids, flag

        def success(self, callback):
            self.callback = callback
            return self

        def failure(self, callback):
            return self

        def run_in_background(self):
            self.callback(col.set_user_flag_for_cards(self.flag, self.card_ids))

    try:
        assert exam.edit_card_button.isHidden() and not exam.edit_card_button.isEnabled()
        assert not exam.edit_shortcut.isEnabled() and not exam.edit_modified.isEnabled()
        assert exam.flag_button.isEnabled()
        assert len(exam.flag_choices) == 8
        assert not exam.flag_button.icon().isNull()
        with patch.object(desktop, 'set_card_flag', FlagOperation):
            col.set_user_flag_for_cards(0, card_ids)
            exam.update_card_actions()
            exam.flag_choices[1].trigger()
            assert col.get_card(card_ids[0]).user_flag() == 1
            assert exam.flag_choices[1].isChecked()
            assert col.get_card(card_ids[1]).user_flag() == 0
            QTest.keyClick(exam, Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
            app.processEvents()
            assert col.get_card(card_ids[0]).user_flag() == 2
            exam.flag_choices[2].trigger()
            assert col.get_card(card_ids[0]).user_flag() == 0
            exam.flag_choices[3].trigger()
            exam.index = 1
            exam.render()
            assert exam.flag_choices[0].isChecked()
            exam.index = 0
            exam.render()
            assert exam.flag_choices[3].isChecked()
            exam.flag_choices[0].trigger()
            assert col.get_card(card_ids[0]).user_flag() == 0
        with patch.object(desktop, 'edit_note') as edit:
            exam.edit_card_button.click()
            QTest.keyClick(exam, Qt.Key.Key_E)
            QTest.keyClick(exam, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
            exam.edit_current_card()
            app.processEvents()
            edit.assert_not_called()
        exam.hide()
        practice.show()
        practice.activateWindow()
        app.processEvents()
        assert practice.edit_card_button.isVisible() and practice.edit_card_button.isEnabled()
        assert practice.edit_shortcut.isEnabled() and practice.edit_modified.isEnabled()
        assert practice.flag_button.isEnabled()
        nid = col.get_card(card_ids[0]).nid
        original = dict(col.get_note(nid).items())
        name = next(iter(original))
        replacement = original[name] + ' (edited)'
        errors = []

        def interact(save):
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, card_actions.NoteEditorDialog)
                assert dialog.note_id == nid
                assert set(dialog.fields) == set(original)
                dialog.fields[name].setPlainText(replacement)
                buttons = dialog.findChild(QDialogButtonBox)
                buttons.button(QDialogButtonBox.StandardButton.Save if save else QDialogButtonBox.StandardButton.Cancel).click()
            except BaseException as error:
                errors.append(error)
                if dialog is not None:
                    dialog.reject()

        QTimer.singleShot(30, lambda: interact(False))
        practice.edit_card_button.click()
        assert not errors, errors
        assert practice.isVisible()
        assert col.db.all('SELECT * FROM notes ORDER BY id') == notes_before

        QTimer.singleShot(30, lambda: interact(True))
        practice.edit_card_button.click()
        assert not errors, errors
        assert practice.isVisible()
        assert dict(col.get_note(nid).items()) == {**original, name: replacement}
        assert practice.session.questions == questions
        assert not practice.session.responses
        assert col.db.all(f'SELECT id, {schedule_fields} FROM cards ORDER BY id') == schedule_before
        # Restore the disposable note for the remaining tests.
        note = col.get_note(nid)
        note[name] = original[name]
        col.update_note(note)
        assert col.db.all('SELECT * FROM revlog ORDER BY id') == revlog_before
    finally:
        for cid, flag in original_flags.items():
            col.set_user_flag_for_cards(flag, [cid])
        exam.deleteLater()
        practice.deleteLater()


def check_audio(desktop, window, app):
    from anki_exam_mode.audio import extract_audio, AudioLinks
    from anki_exam_mode.engine import Question
    from anki.sound import SoundOrVideoTag, TTSTag

    clean, tags = extract_audio('Hello [sound:hello.mp3] [anki:tts lang=en_US]Hello[/anki:tts]')
    assert clean.strip() == 'Hello'
    assert isinstance(tags[0], SoundOrVideoTag) and tags[0].filename == 'hello.mp3'
    assert isinstance(tags[1], TTSTag) and tags[1].lang == 'en_US'
    cid = window.col.db.scalar('SELECT id FROM cards LIMIT 1')
    open_question = Question(cid, 'Prompt [sound:prompt.mp3]', ('Answer [sound:answer.mp3]',))
    choice = Question(cid, 'Choose', ('A [sound:a.mp3]',), ('A [sound:a.mp3]', 'B [sound:b.mp3]'), (0,))
    exam = desktop.ExamDialog(desktop.Session([open_question, choice], 2, random_order=False), 0, window.col.media.dir())
    try:
        with patch.object(desktop, 'play_audio') as play:
            exam.show()
            app.processEvents()
            assert play.call_args.args[0][0].filename == 'prompt.mp3'
            assert all('[sound:' not in view.toPlainText() for view in exam.findChildren(QTextBrowser))
            exam.reveal()
            app.processEvents()
            assert play.call_args.args[0][0].filename == 'answer.mp3'
            assert not exam.next.isVisible()
            exam.self_grade(True)
            app.processEvents()
            assert exam.index == 1
            buttons = {button.text(): button for button in exam.scroll.widget().findChildren(QPushButton)}
            buttons['▶ Play option B audio'].click()
            assert play.call_args.args[0][0].filename == 'b.mp3'
            assert not exam.session.responses.get(1)
        strict = desktop.ExamDialog(desktop.Session([open_question], 1), 0, window.col.media.dir(), strict=True)
        with patch.object(desktop, 'play_audio') as play:
            strict.show()
            app.processEvents()
            assert play.call_args.args[0][0].filename == 'prompt.mp3'
            assert not any('answer audio' in button.text() for button in strict.findChildren(QPushButton))
        strict.reject()
        strict.deleteLater()
        links = AudioLinks()
        html = links.field('Answer [sound:answer.mp3]')
        assert '[sound:' not in html and 'assessment-audio:0' in html
        with patch('anki_exam_mode.audio.play_audio') as play:
            assert links.clicked(QUrl('assessment-audio:0'))
            assert play.call_args.args[0][0].filename == 'answer.mp3'
    finally:
        exam.reject()
        exam.deleteLater()


def check_binary_layout(desktop, app, media_dir):
    from anki_exam_mode.engine import Question
    from anki_exam_mode.exam_widgets import AnswerCard, FieldView

    def question(options, correct_indices=(0,)):
        return Question(1, 'Choose the correct answer', tuple(options[i] for i in correct_indices), options, correct_indices)

    questions = [
        question(('<b>FALSO</b>', '<i>Verdadero</i>')),
        question(('Non', 'Oui'), (1,)),
        question(('A long answer with several words that needs to wrap inside its card. ' * 2,
                  'Another longer answer, with different wording and a little more information. ' * 2), (1,)),
        question(('Yes', 'No'), (0, 1)),
        question(('<img src="exam-mode-triangle.png">', '<img src="exam-mode-square.png">')),
    ]
    session = desktop.Session(questions, len(questions), random_order=False)
    exam = desktop.ExamDialog(session, 0, media_dir)
    exam.show()
    app.processEvents()

    def cards(horizontal):
        app.processEvents()
        buttons = exam.scroll.widget().findChildren(AnswerCard)
        assert len(buttons) == 2
        if horizontal:
            assert all(button.property('binary') for button in buttons)
            assert buttons[0].y() == buttons[1].y()
            assert buttons[0].geometry().right() < buttons[1].geometry().left()
            assert abs(buttons[0].width() - buttons[1].width()) <= 1
        else:
            assert not any(button.property('binary') for button in buttons)
            assert buttons[0].geometry().bottom() < buttons[1].geometry().top()
        return buttons

    def icons(buttons):
        return [icon.text() if (icon := card.findChild(QLabel, 'binaryIcon')) else None for card in buttons]

    try:
        assert exam.instructions.text() == 'True or false'
        assert icons(cards(True)) == ['×', '✓']
        exam.select_option(0)
        exam.next.click()
        assert session.results()['correct'] == 1
        assert cards(True)[0].property('result') == 'correct'
        exam.jump(1)
        assert exam.instructions.text() == 'Yes or no'
        assert icons(cards(True)) == ['×', '✓']
        exam.select_option(0)
        exam.next.click()
        assert cards(True)[0].property('result') == 'incorrect'
        assert cards(True)[1].property('result') == 'correct'
        exam.jump(2)
        exam.resize(480, 720)
        assert exam.instructions.text() == 'Select one answer'
        assert icons(cards(True)) == [None, None]
        exam.select_option(0)
        exam.next.click()
        for card in cards(True):
            field = card.findChild(FieldView)
            marker = card.findChild(QLabel, 'answerResult')
            assert field is not None and marker is not None
            assert marker.mapTo(card, marker.rect().topLeft()).y() >= field.mapTo(card, field.rect().bottomLeft()).y(), (card.geometry(), field.geometry(), marker.geometry(), card.sizeHint(), card.minimumSizeHint())
        exam.jump(3)
        assert exam.instructions.text() == 'Select all that apply'
        assert icons(cards(False)) == [None, None]
        exam.jump(4)
        assert icons(cards(True)) == [None, None]
        assert all(card.findChild(FieldView) is not None for card in cards(True))
    finally:
        exam.reject()
        exam.deleteLater()


def check_practice_feedback(desktop, app, media_dir, recall, choice):
    single = replace(choice, explanation='<b>Explanation text</b>', source='Source text')
    multiple = replace(single, answers=('1', '10'), correct_indices=(0, 9))
    open_question = replace(recall, explanation='Recall explanation')
    blank = replace(choice, explanation='<div><br></div>')
    session = desktop.Session([single, multiple, open_question, blank], 4, random_order=False)
    exam = desktop.ExamDialog(session, 0, media_dir)
    exam.show()
    app.processEvents()

    def feedback():
        return exam.scroll.widget().findChild(QWidget, 'practiceFeedback')

    def button(label):
        return next(button for button in exam.scroll.widget().findChildren(QPushButton) if button.text() == label)

    try:
        assert feedback() is None and not exam.next.isEnabled()
        exam.select_option(0)
        assert feedback() is None and not session.responses and exam.progress.value() == 1
        assert exam.question_links[0].property('grade') == 'unanswered'
        button('Clear answer').click()
        assert not exam.next.isEnabled()
        exam.select_option(0)
        exam.next.click()
        assert exam.index == 0 and exam.next.text() == 'Next question'
        assert feedback().isVisible()
        assert [view.toPlainText() for view in feedback().findChildren(QTextBrowser)] == [
            'Explanation text', 'Source text',
        ]
        cards = exam.choice_group.buttons()
        assert cards[0].property('result') == 'incorrect' and cards[9].property('result') == 'correct'
        assert cards[0].isChecked() and not cards[9].isChecked()
        assert all(not card.isEnabled() for card in cards)
        assert exam.question_links[0].property('grade') == 'incorrect'
        exam.next.click()
        assert exam.index == 1 and not exam.next.isEnabled()
        exam.select_option(1)
        exam.select_option(0)
        assert feedback() is None
        exam.next.click()
        assert feedback().isVisible()
        cards = exam.choice_group.buttons()
        assert [index for index, card in enumerate(cards) if card.property('result') == 'correct'] == [0, 9]
        assert cards[1].property('result') == 'incorrect'
        exam.jump(2)
        assert feedback() is None
        exam.next.click()
        assert feedback().findChild(QTextBrowser).toPlainText() == 'Recall explanation'
        exam.jump(1)
        assert feedback().isVisible()
        exam.select_option(9)
        assert not exam.choice_group.buttons()[9].isChecked()
        assert set(session.responses[1]) == {0, 1}
        exam.jump(3)
        exam.select_option(9)
        exam.next.click()
        assert exam.next.text() == 'Finish practice'
        assert feedback() is None
    finally:
        exam.reject()
        exam.deleteLater()


def check_complex_bank(action, desktop, window, app):
    collection = window.col
    bank_deck_ids = {
        deck.id for deck in collection.decks.all_names_and_ids() if deck.name.startswith(f'{BANK}::')
    }
    rows = [(card, note, deck) for card, note, deck in collection.db.all('SELECT id, nid, did FROM cards')
            if deck in bank_deck_ids]
    assert len(rows) == 74 and len({note for _, note, _ in rows}) == 73
    deck_for_card = {card: deck for card, _, deck in rows}
    outcomes = []
    exam_class = desktop.ExamDialog
    overview_bar = {}
    built_in_links = []
    # Exercise the real Anki-generated study table and native button markup.
    window.button = MethodType(AnkiQt.button, window)
    overview = object.__new__(Overview)
    overview.mw = window
    overview.bottom = SimpleNamespace(draw=lambda **kwargs: overview_bar.update(kwargs))
    overview._linkHandler = MethodType(lambda _, url: built_in_links.append(url), overview)
    with patch.object(collection.decks, 'get_current_id', return_value=collection.decks.id(BANK)):
        content = OverviewContent(deck=BANK, shareLink='', desc='', table=Overview._table(overview))
    original_table = content.table
    aqt.gui_hooks.overview_will_render_content(overview, content)
    assert 'id="study"' in content.table and 'id="anki-assessment-start"' in content.table
    assert content.table.index('id="study"') < content.table.index('id="anki-assessment-start"')
    assert 'Assessment…' in content.table
    assert content.table.count('autofocus') == original_table.count('autofocus')
    assert content.table.count('anki-assessment-start') == 1
    Overview._renderBottom(overview)
    assert 'anki-exam-mode:setup' not in overview_bar['buf']
    overview_bar['link_handler']('description')
    assert built_in_links == ['description']

    # A finished deck does not render the study table; retain the secondary
    # access point without leaving a duplicate on ordinary decks.
    Overview._renderBottom(overview)
    assert 'Assessment…' in overview_bar['buf']
    assert 'anki-exam-mode:setup' in overview_bar['buf']
    with patch.object(desktop, 'start') as launch:
        assert overview_bar['link_handler']('anki-exam-mode:setup') is True
        launch.assert_called_once_with(initial_deck_id=collection.decks.get_current_id())
    assert aqt.gui_hooks.webview_did_receive_js_message((False, None), 'anki-exam-mode:setup', object()) == (False, None)

    def start(order, count, *, strict=False, seed=0, from_overview=False):

        def route(dialog):
            if dialog.windowTitle() == 'Assessment setup':
                assert dialog.findChild(QListWidget) is None
                selectors = {box.accessibleName(): box for box in dialog.findChildren(QComboBox)}
                go = next(button for button in dialog.findChildren(QPushButton) if button.text() in ('Start practice', 'Start exam'))
                if from_overview:
                    assert 'Deck' not in selectors
                    assert not any(button.text() == 'Choose several…' for button in dialog.findChildren(QPushButton))
                    deck_name = next(label for label in dialog.findChildren(QLabel) if label.accessibleName() == 'Current deck')
                    assert deck_name.text() == BANK
                    dialog.show()
                    app.processEvents()
                    assert deck_name.height() >= deck_name.heightForWidth(deck_name.width())
                else:
                    selectors['Deck'].setCurrentText(BANK)
                assert go.isEnabled()
                selectors['Question order'].setCurrentIndex(selectors['Question order'].findData(order))
                next(button for button in dialog.findChildren(QPushButton)
                     if button.text() == ('Exam' if strict else 'Practice')).click()
                dialog.findChild(QSpinBox).setValue(count)
                return QDialog.DialogCode.Accepted
            assert dialog.windowTitle() == 'Map note type fields', dialog.windowTitle()
            configure_choice_mapping(dialog, CUSTOM_MAPPING)
            return dialog.result()

        class CheckedExam(exam_class):
            def exec(self):
                assert self.strict is strict
                questions = self.session.questions
                assert len(questions) == min(count, 72)
                assert len({question.card_id for question in questions}) == len(questions)
                assert all(question.prompt != INVALID_PROMPT for question in questions)
                if order == 'most_lapses':
                    assert [question.prompt for question in questions[:2]] == [TOP_LAPSES, REVERSE_PROMPT]
                    self.show()
                    app.processEvents()
                    assert self.scroll.widget().findChild(QWidget, 'practiceFeedback') is None
                    self.select_option(0)
                    self.next.click()
                    assert self.scroll.widget().findChild(QWidget, 'practiceFeedback').isVisible()
                elif order == 'shortest_interval':
                    assert [question.prompt for question in questions] == [SHORTEST_INTERVAL, REVERSE_PROMPT]
                    self.select_option(0)
                    assert self.scroll.widget().findChild(QWidget, 'practiceFeedback') is None
                    self.next.click()
                    assert self.index == 1 and self.answer_input is not None
                    self.jump(0)
                    assert self.index == 1
                elif order == 'oldest_added':
                    image_index = next(index for index, question in enumerate(questions)
                                       if 'shape with three sides' in question.prompt)
                    self.show()
                    self.jump(image_index)
                    app.processEvents()
                    image_view, = [
                        view for view in self.scroll.widget().findChildren(QTextBrowser)
                        if view.isVisible() and 'exam-mode-triangle.png' in view.toHtml()
                    ]
                    image = image_view.document().resource(
                        QTextDocument.ResourceType.ImageResource, QUrl('exam-mode-triangle.png'),
                    )
                    assert not image.isNull() and image_view.height() > 0
                outcomes.append(questions)
                # This is a sampling-only run, not an unfinished user session.
                self.checkpoint_timer.stop()
                self.timer.stop()
                self.pending_store.discard(self.pending.token)
                self.pending_ready = False
                return QDialog.DialogCode.Rejected

        with (
            patch.object(QDialog, 'exec', route),
            patch.object(desktop, 'ExamDialog', CheckedExam),
            patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes) as confirm,
            patch('anki_exam_mode.engine.random.shuffle', side_effect=Random(seed).shuffle),
        ):
            if from_overview:
                with patch.object(collection.decks, 'get_current_id', return_value=collection.decks.id(BANK)):
                    assert aqt.gui_hooks.webview_did_receive_js_message(
                        (False, None), 'anki-exam-mode:setup', overview) == (True, None)
            else:
                action.trigger()
        assert confirm.call_args.args[2] == (
            f'Skipped incompatible questions: 1. Continue with {min(count, 72)} questions?'
        )

    start('random', 24, seed=1)
    start('random', 24, seed=2)
    start('most_lapses', 2)
    start('shortest_interval', 2, strict=True, from_overview=True)
    start('oldest_added', 100)
    first, second, _, _, full_bank = outcomes
    assert {question.card_id for question in first} != {question.card_id for question in second}
    assert all(len({deck_for_card[question.card_id] for question in attempt}) == 3 for attempt in (first, second))
    image_question = next(question for question in full_bank if 'shape with three sides' in question.prompt)
    assert '<img src=' in image_question.answers[0] and 'exam-mode-triangle.png' in image_question.answers[0]
    assert (Path(collection.media.dir()) / 'exam-mode-triangle.png').is_file()
    custom_question = next(question for question in full_bank if 'Wimbledon' in question.prompt)
    assert custom_question.answers == ('Tennis',) and custom_question.explanation and custom_question.source
    assert sum(question.prompt == REVERSE_PROMPT for question in full_bank) == 1
    print('Complex bank passed: 74 cards, 72 usable questions across three subdecks, both modes and ranked sampling.')


def check_strict_exam(desktop, app, media_dir, recall, choice, *, record_attempt=None):
    choice = replace(choice, explanation='Hidden during exam', source='Hidden source')
    session = desktop.Session([recall, recall, choice], 3, random_order=False)
    exam = desktop.ExamDialog(session, 0, media_dir, require_all=True, strict=True, record_attempt=record_attempt)
    exam.show()
    exam.activateWindow()
    app.processEvents()
    try:
        assert not exam.previous.isVisible() and not exam.question_links and not exam.position.isVisible()
        exam.resize(1600, 720)
        app.processEvents()
        assert exam.content.width() == exam.MAX_CONTENT_WIDTH
        assert abs(exam.content.geometry().center().x() - exam.contentsRect().center().x()) <= 1
        assert exam.scroll.width() == exam.progress.width() == exam.content.width()
        assert exam.next.isEnabled() and not exam.assessment[True].isVisible()
        assert exam.answer_input.hasFocus()
        assert exam.progress.value() == 1
        exam.next.click()
        app.processEvents()
        assert exam.index == 1 and exam.open_responses == {0: ''}
        assert exam.answer_input.hasFocus()
        exam.jump(0)
        assert exam.index == 1 and exam.progress.value() == 2
        exam.answer_input.setFocus()
        QTest.keyClick(exam.answer_input, Qt.Key.Key_2)
        QTest.keyClick(exam.answer_input, Qt.Key.Key_Return)
        QTest.keyClicks(exam.answer_input, '<b>text</b>')
        assert exam.index == 1 and exam.answer_input.toPlainText() == '2\n<b>text</b>'
        QTest.keyClick(exam.answer_input, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        assert exam.index == 2 and exam.progress.value() == 3
        assert not exam.next.isEnabled()
        exam.confirm_finish()
        assert exam.confirmation is None
        exam.select_option(9)
        assert exam.next.isEnabled() and session.responses == {2: (9,)}
        assert exam.scroll.widget().findChild(QWidget, 'practiceFeedback') is None
        exam.next.click()
        exam.confirmation.button(QMessageBox.StandardButton.No).click()
        assert exam.confirmation is None and not exam.finishing

        def grade_open(dialog):
            assert 'Answered mentally' in dialog.content.toPlainText()
            assert 'Recall answer' in dialog.content.toPlainText()
            dialog.grade(True)
            assert '2\n<b>text</b>' in dialog.content.toPlainText()
            dialog.grade(False)
            assert dialog.finish_button.isEnabled()
            dialog.complete_review()
            return dialog.result()

        def show_score(dialog):
            assert session.results()['correct'] == 2
            assert session.results()['incorrect'] == 1 and session.results()['unanswered'] == 0
            assert dialog.open_responses == {0: '', 1: '2\n<b>text</b>'}
            return desktop.TRY_AGAIN

        with patch.object(desktop.OpenAnswerReviewDialog, 'exec', grade_open), patch.object(desktop.ResultsDialog, 'exec', show_score):
            exam.next.click()
            exam.confirmation.button(QMessageBox.StandardButton.Yes).click()
        assert exam.result() == desktop.TRY_AGAIN
    finally:
        exam.deleteLater()

    timed = desktop.Session([recall, recall, recall], 3, random_order=False)
    exam = desktop.ExamDialog(timed, 1, media_dir, strict=True, record_attempt=record_attempt)
    try:
        exam.next.click()
        exam.deadline = time.monotonic()
        with patch.object(desktop.OpenAnswerReviewDialog, 'exec', grade_open_timed), patch.object(desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            exam.tick()
        assert timed.results()['correct'] == 1 and timed.results()['unanswered'] == 2
    finally:
        exam.deleteLater()

    # Leaving the exam or abandoning open-answer grading must not append history.
    abandoned = desktop.Session([recall], 1)
    exam = desktop.ExamDialog(abandoned, 0, media_dir, strict=True, record_attempt=record_attempt)
    exam.reject()
    exam.deleteLater()
    exam = desktop.ExamDialog(abandoned, 0, media_dir, strict=True, record_attempt=record_attempt)
    exam.answer_input.setPlainText('some text')
    with patch.object(desktop.OpenAnswerReviewDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
        exam.finish(submitted=True)
    exam.deleteLater()


def check_generated_flow(desktop, app, media_dir):
    from aqt.qt import QVBoxLayout
    from anki_exam_mode.engine import Question
    from anki_exam_mode.rule_controls import add_rule_controls

    setup = QDialog()
    layout = QVBoxLayout(setup)
    form = QFormLayout()
    layout.addLayout(form)
    rules = add_rule_controls(form, layout)
    setup.show()
    app.processEvents()
    warning = next(label for label in setup.findChildren(QLabel) if label.text().startswith('Experimental:'))
    assert not warning.isVisible()
    open_mode = rules['open_mode']
    open_mode.setCurrentIndex(open_mode.findData('generated'))
    assert warning.isVisible() and warning.wordWrap()
    open_mode.setCurrentIndex(open_mode.findData('auto'))
    assert not warning.isVisible()
    setup.close()

    questions = [Question(i, f'Capital of country {i}?', (answer,), note_type_id=1)
                 for i, answer in enumerate(('London', 'Paris', 'Dublin', 'Rome'))]
    session = desktop.Session(questions, 1, random_order=False, open_mode='generated')
    exam = desktop.ExamDialog(session, 0, media_dir)
    exam.show()
    app.processEvents()
    try:
        assert 'Generated options' in exam.instructions.text()
        assert exam.choice_group is not None and len(exam.choice_group.buttons()) == 4
        exam.select_option(session.questions[0].correct_indices[0])
        exam.next.click()
        assert session.results()['correct'] == 1
    finally:
        exam.reject()
        exam.deleteLater()


def check_hint_flow(desktop, app, media_dir):
    from anki_exam_mode.engine import Question

    questions = [
        Question(0, 'Capital?', ('London',), hint='On the Thames'),
        Question(0, 'Pick one', ('A',), ('A', 'B', 'C', 'D'), (0,)),
    ]
    session = desktop.Session(questions, 2, random_order=False, open_mode='type', allow_hints=True)
    exam = desktop.ExamDialog(session, 0, media_dir)
    exam.show()
    app.processEvents()
    try:
        assert exam.answer_input is not None and exam.hint_button.isEnabled()
        exam.answer_input.setPlainText('Lon')
        exam.hint_button.click()
        assert session.hints(0)[0] and exam.answer_input.toPlainText() == 'Lon'
        exam.hint_button.click()
        assert session.hints(0)[1] == '______'
        exam.jump(1)
        exam.select_option(1)
        exam.hint_button.click()
        eliminated = session.hints(1)[2]
        assert len(eliminated) == 2
        for index in eliminated:
            assert not exam.choice_group.button(index).isEnabled()
            exam.select_option(index)
            assert index not in exam.choice_drafts.get(1, ())
        assert not exam.hint_button.isEnabled()
        exam.select_option(0)
        exam.next.click()
        assert session.responses[1] == (0,)
        exam.jump(0)
        assert exam.answer_input.toPlainText() == 'Lon'
        exam.answer_input.setPlainText('London')
        exam.next.click()
        assert exam.index in exam.revealed and exam.answer_input is None
        assert not exam.hint_button.isEnabled()
        assert exam.open_responses[0] == 'London'
        exam.self_grade(True)
        assert session.hint_summary()['correct_with_hints'] == 2
    finally:
        exam.reject()
        exam.deleteLater()

    session = desktop.Session(questions, 2, random_order=False, open_mode='free', allow_hints=True)
    exam = desktop.ExamDialog(session, 0, media_dir, strict=True)
    exam.show()
    app.processEvents()
    try:
        assert exam.answer_input is None and exam.next.isEnabled()
        exam.hint_button.click()
        assert session.hints(0)[0]
        exam.next.click()
        assert exam.index == 1 and exam.open_responses == {0: ''}
    finally:
        exam.reject()
        exam.deleteLater()


def check_open_answer_flow(desktop, app, media_dir, recall):
    from anki_exam_mode.exam_widgets import FieldView

    session = desktop.Session([recall] * 3, 3, random_order=False)
    exam = desktop.ExamDialog(session, 0, media_dir, strict=True)
    exam.show()
    exam.activateWindow()
    app.processEvents()
    try:
        assert exam.answer_input.hasFocus()
        prompt = exam.scroll.widget().findChild(FieldView)
        assert prompt.document().defaultTextOption().alignment() & Qt.AlignmentFlag.AlignHCenter
        assert not exam.short_open_field('A long paragraph ' * 10)
        assert not exam.short_open_field('<ul><li>item</li></ul>')
        assert exam.skip.isVisible() and exam.skip.isEnabled()
        exam.skip.click()
        assert exam.index == 1 and not exam.open_responses
        exam.answer_input.setPlainText('Recall answer')
        assert not exam.skip.isEnabled()
        exam.next.click()
        assert exam.index == 2 and exam.progress.value() == 3
        assert exam.skip.isEnabled() and exam.skip.text() == 'Skip and finish'
        def grade(dialog):
            assert dialog.open_responses == {1: 'Recall answer'}
            assert dialog.table.rowCount() == 1
            assert dialog.match_button.isEnabled()
            dialog.mark_exact_matches()
            assert dialog.finish_button.isEnabled()
            assert dialog.table.item(0, 4).text() == 'Correct'
            # User can change the suggested grade before finishing.
            dialog.grade(False)
            assert dialog.table.item(0, 4).text() == 'Incorrect'
            dialog.grade(True)
            dialog.complete_review()
            return dialog.result()
        with patch.object(desktop.OpenAnswerReviewDialog, 'exec', grade), patch.object(desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            exam.skip.click()
            exam.confirmation.button(QMessageBox.StandardButton.Yes).click()
        assert session.results()['correct'] == 1 and session.results()['unanswered'] == 2
    finally:
        exam.deleteLater()

    from anki_exam_mode.results import OpenAnswerReviewDialog
    review_session = desktop.Session([recall] * 3, 3)
    review = OpenAnswerReviewDialog(None, review_session, {0: 'Recall answer', 1: 'wrong', 2: ''},
                                    QUrl.fromLocalFile(str(media_dir) + '/'), 'Blue')
    review.show()
    review.activateWindow()
    app.processEvents()
    try:
        assert review.table.rowCount() == 3 and not review.finish_button.isEnabled()
        review.mark_exact_matches()
        assert review.progress.value() == 1 and review.table.item(0, 4).text() == 'Correct'
        review.table.selectRow(2)
        QTest.keyClick(review.table, Qt.Key.Key_2)
        app.processEvents()
        assert review.table.item(2, 4).text() == 'Correct'
        assert review.table.currentRow() == 1
        QTest.keyClick(review.table, Qt.Key.Key_1)
        app.processEvents()
        assert review.finish_button.isEnabled() and review.progress.value() == 3
        assert not review_session.responses
        review.table.selectRow(0)
        review.grade(False)
        review.complete_review()
        assert review_session.responses == {0: False, 1: False, 2: True}
    finally:
        review.deleteLater()

    # Early submission with a blank field leaves it unanswered; advancing a final
    # blank deliberately records a mental answer for self-assessment.
    session = desktop.Session([recall] * 2, 2, random_order=False)
    exam = desktop.ExamDialog(session, 0, media_dir, strict=True)
    try:
        with patch.object(desktop.OpenAnswerReviewDialog, 'exec') as review, patch.object(desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            exam.confirm_finish()
            exam.confirmation.button(QMessageBox.StandardButton.Yes).click()
            review.assert_not_called()
        assert session.results()['unanswered'] == 2
    finally:
        exam.deleteLater()

    session = desktop.Session([recall], 1)
    exam = desktop.ExamDialog(session, 0, media_dir, strict=True)
    try:
        with patch.object(desktop.OpenAnswerReviewDialog, 'exec', grade_open_timed), patch.object(desktop.ResultsDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            exam.next.click()
            exam.confirmation.button(QMessageBox.StandardButton.Yes).click()
        assert session.results()['correct'] == 1
    finally:
        exam.deleteLater()


def grade_open_timed(dialog):
    assert dialog.open_responses == {0: ''}
    dialog.grade(True)
    dialog.complete_review()
    return dialog.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('--prepare', action='store_true')
    args = parser.parse_args()
    base = args.base.resolve()
    if args.prepare:
        if not base.is_dir() or any(base.iterdir()):
            parser.error('--prepare requires an empty directory')
        (base / MARKER).touch()
    elif not (base / MARKER).is_file():
        parser.error('the directory was not prepared by this script')
    app = QApplication([])
    # Normally initialized by the Anki launcher, not our standalone QApplication.
    QDir.addSearchPath('icons', str(Path(aqt.__file__).resolve().parent.parent / '_aqt/data/qt/icons'))
    set_lang('en_US')
    manager = ProfileManager(base)
    manager.setupMeta()
    if args.prepare:
        prepare(base, manager)
    else:
        smoke(manager, app)
        print('Desktop smoke passed: practice and exam modes, presets, mappings, grading, timing and unchanged collection rows.')


if __name__ == '__main__':
    main()
