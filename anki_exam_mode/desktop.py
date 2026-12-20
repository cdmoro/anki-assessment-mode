"""Anki Desktop setup and exam dialogs."""

from math import ceil
from pathlib import Path
import re
import sqlite3
import sys
import time

from aqt import gui_hooks, mw
from aqt.operations.card import set_card_flag
from aqt.overview import Overview
from aqt.deckbrowser import DeckBrowser
from aqt.qt import (
    QAction, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox, QPushButton,
    QComboBox, QFont, QKeySequence, QPlainTextEdit, QProgressBar, QScrollArea, QShortcut, QSizePolicy, QSpinBox,
    QTextDocumentFragment, QTimer, QUrl,
    Qt, QVBoxLayout, QWidget, sip,
)
from aqt.utils import showInfo

from .answer_layout import boolean_options
from .card_actions import edit_note, flag_icon, flags_for, get_card
from .audio import extract_audio, strip_audio, play_audio, stop_audio
from .deck_picker import DeckPicker
from .engine import Session
from .exam_widgets import AnswerCard, FieldView, style_dialog
from .history import HistoryStore
from .history_dialog import HistoryDialog
from .mapping_dialog import edit_mapping
from .mappings import MappingStore, known_mapping, suggested_mapping, valid_mapping
from .question_bank import bank_counts, field_names, load_questions
from .exclusion_dialog import ExclusionController, ExclusionsDialog
from .pending import PendingSession, PendingStore
from .results import OpenAnswerReviewDialog, ResultsDialog, TRY_AGAIN
from .settings import DEFAULT_ACCENT, ExamSettings, normalize_rules
from .rule_controls import add_rule_controls, apply_rules, read_rules
from .preferences_dialog import PresetManager, SettingsDialog
from .overview_button import BUTTON_ID, COMMAND, LABEL, insert_button
from .recent_assessments import (
    HISTORY_COMMAND, NEW_COMMAND, RETRY_PREFIX, RECENT_LIMIT, SECTION_ID, render_recent_assessments,
)


def add_presets(dialog, form, settings, rules):
    preset = QComboBox()
    preset.setAccessibleName('Preset')
    save = QPushButton('Save preset…')
    save.setAutoDefault(False)
    row = QHBoxLayout()
    row.addWidget(preset, 1)
    row.addWidget(save)
    form.insertRow(2, 'Preset', row)

    def select_preset():
        name = preset.currentData()
        if name is None:
            return
        apply_rules(rules, settings.presets[name])

    def refresh(name=None):
        preset.blockSignals(True)
        preset.clear()
        preset.addItem('No preset', None)
        for saved in sorted(settings.presets, key=str.casefold):
            preset.addItem(saved, saved)
        preset.setCurrentIndex(max(0, preset.findData(name)))
        preset.blockSignals(False)
        select_preset()

    def save_preset():
        current = preset.currentData()
        name, accepted = QInputDialog.getText(
            dialog, 'Save preset', 'Preset name', text=current or '',
        )
        name = name.strip()
        if not accepted or not name:
            return
        presets = settings.presets
        if name in presets and QMessageBox.question(
            dialog, 'Replace preset', f'Replace “{name}” with the current settings?',
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            if rules['question_order'].currentData() == 'custom_field' and not rules['order_field'].currentData():
                raise ValueError('Choose a custom order field.')
            settings.put_preset(name, read_rules(rules))
        except ValueError as error:
            showInfo(str(error), parent=dialog)
            return
        except OSError:
            showInfo('Assessment Mode could not save the preset.', parent=dialog)
            return
        refresh(name)

    preset.currentIndexChanged.connect(select_preset)
    save.clicked.connect(save_preset)
    refresh()
    return preset


def show_history(parent=None, *, deck_id=None, mode=None, launch_new=True):
    collection = mw.col
    if collection is None:
        return
    parent = parent or mw
    profile_directory = mw.pm.profileFolder()
    try:
        settings = ExamSettings(profile_directory)
        store = HistoryStore(profile_directory)
        dialog = HistoryDialog(
            parent, store, collection.decks.all_names_and_ids(), settings.accent,
            deck_id=deck_id, mode=mode,
        )
    except (OSError, sqlite3.Error, ValueError):
        showInfo('Assessment Mode could not read the history for this profile.', parent=parent)
        return
    dialog.exec()
    requested = dialog.requested_assessment
    dialog.deleteLater()
    if requested is not None and launch_new:
        start(initial_deck_id=requested[0], initial_mode=requested[1])
    return requested


def show_presets():
    if mw.col is None:
        return
    try:
        dialog = PresetManager(mw, ExamSettings(mw.pm.profileFolder()))
        dialog.exec()
        dialog.deleteLater()
    except (OSError, ValueError):
        showInfo('Assessment Mode could not read presets for this profile.', parent=mw)


def show_settings():
    if mw.col is None:
        return
    try:
        dialog = SettingsDialog(mw, ExamSettings(mw.pm.profileFolder()))
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted:
            refresh_recent_assessments()
    except (OSError, ValueError):
        showInfo('Assessment Mode could not read settings for this profile.', parent=mw)


def show_exclusions(parent=None, *, deck_id=None):
    if mw.col is None:
        return
    parent = parent or mw
    try:
        controller = ExclusionController(mw)
        accent = ExamSettings(mw.pm.profileFolder()).accent
        dialog = ExclusionsDialog(parent, controller, accent, deck_id=deck_id)
        dialog.exec()
        dialog.deleteLater()
    except (OSError, sqlite3.Error, ValueError):
        showInfo('Assessment Mode could not read the excluded questions.', parent=parent)


def browser_exclusion_actions(browser, menu):
    """Bulk exclusion or restoration of selected notes, not individual cards."""
    ids = set(browser.selected_notes())
    if not ids or mw.col is None:
        return
    controller = ExclusionController(mw)
    try:
        excluded = controller.store.ids()
    except (OSError, sqlite3.Error):
        return
    submenu = menu.addMenu('Assessment Mode')

    def change(restore):
        selected = set(browser.selected_notes())
        try:
            if restore:
                controller.store.restore(selected)
            else:
                controller.exclude_notes(selected)
        except (OSError, sqlite3.Error, ValueError):
            showInfo('Could not update excluded questions.', parent=browser)

    exclude = submenu.addAction('Exclude from exams')
    exclude.setEnabled(bool(ids - excluded))
    exclude.triggered.connect(lambda _: change(False))
    restore = submenu.addAction('Restore to exams')
    restore.setEnabled(bool(ids & excluded))
    restore.triggered.connect(lambda _: change(True))


_assessment_active = False


def start(*, initial_deck_id=None, initial_mode=None, retry_rules=None):
    global _assessment_active
    if _assessment_active:
        return
    _assessment_active = True
    try:
        # A history shortcut from a results dialog requests another setup.
        # Unwind the completed assessment before starting the next one.
        while True:
            requested = _start(initial_deck_id=initial_deck_id, initial_mode=initial_mode, retry_rules=retry_rules)
            if requested is None:
                break
            initial_deck_id, initial_mode = requested
            retry_rules = None
    finally:
        _assessment_active = False


def _start(*, initial_deck_id=None, initial_mode=None, retry_rules=None):
    collection = mw.col
    if collection is None:
        return

    profile_directory = mw.pm.profileFolder()
    try:
        settings = ExamSettings(profile_directory)
    except (OSError, ValueError):
        showInfo('Assessment Mode could not read the settings file for this profile.')
        return

    pending_store = PendingStore(profile_directory)
    exclusions = ExclusionController(mw)
    deck_names = collection.decks.all_names_and_ids()
    decks_by_id = {deck.id: deck for deck in deck_names}
    scoped_deck = decks_by_id.get(initial_deck_id)

    def scope_for(selected):
        return [deck.id for deck in deck_names if
                deck.id == selected.id or deck.name.startswith(selected.name + '::')]

    # A historical retry starts a fresh assessment using its saved parameters,
    # independently of presets and the deck's most recent setup.
    if retry_rules is not None:
        if scoped_deck is None or initial_mode not in ('practice', 'exam'):
            showInfo('The deck or mode for this assessment is no longer available.', parent=mw)
            return
        try:
            pending_sessions = pending_store.sessions(scoped_deck.id)
        except (OSError, sqlite3.Error, ValueError):
            showInfo('Assessment Mode could not read saved sessions.', parent=mw)
            return
        return _launch_assessment(
            collection, profile_directory, settings, pending_store, exclusions,
            scoped_deck, scope_for(scoped_deck), initial_mode,
            {**normalize_rules(retry_rules), 'mode': initial_mode}, pending_sessions,
        )

    dialog = QDialog(mw)
    dialog.setWindowTitle('Assessment setup')
    style_dialog(dialog, settings.accent, native_background=True)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(24, 20, 24, 20)
    outer.setSpacing(10)
    heading = QLabel('Assessment setup')
    heading.setObjectName('heading')
    outer.addWidget(heading)
    setup_scroll = QScrollArea()
    setup_scroll.setFrameShape(QFrame.Shape.NoFrame)
    setup_scroll.setWidgetResizable(True)
    setup_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    setup_body = QWidget()
    layout = QVBoxLayout(setup_body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    setup_scroll.setWidget(setup_body)
    outer.addWidget(setup_scroll, 1)
    counts = None
    resume_selection = None
    pending_sessions = {}
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    layout.addLayout(form)

    mode = QButtonGroup(dialog)
    mode_row = QHBoxLayout()
    mode_row.setSpacing(0)
    for identifier, label in enumerate(('Practice', 'Exam')):
        button = QPushButton(label)
        button.setObjectName('modeSegment')
        button.setProperty('segment', 'first' if identifier == 0 else 'last')
        button.setCheckable(True)
        button.setAutoDefault(False)
        mode.addButton(button, identifier)
        mode_row.addWidget(button, 1)
    mode.button(1 if settings.default_mode == 'exam' else 0).setChecked(True)
    mode_hint = QLabel()
    mode_hint.setObjectName('subtle')
    mode_hint.setWordWrap(True)
    mode_layout = QVBoxLayout()
    mode_layout.setSpacing(5)
    mode_layout.addLayout(mode_row)
    mode_layout.addWidget(mode_hint)
    form.addRow('Mode', mode_layout)

    decks = None
    if scoped_deck is not None:
        deck_name = QLabel(scoped_deck.name)
        deck_name.setAccessibleName('Current deck')
        deck_name.setTextFormat(Qt.TextFormat.PlainText)
        deck_name.setWordWrap(True)
        deck_name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        deck_name.setToolTip(scoped_deck.name + '\nSubdecks are included.')
        form.addRow('Deck', deck_name)
    else:
        decks = DeckPicker(deck_names)
        form.addRow('Deck', decks)
    pending_panel = QWidget()
    pending_layout = QVBoxLayout(pending_panel)
    pending_layout.setContentsMargins(0, 0, 0, 0)
    pending_layout.setSpacing(6)
    pending_rows = {}
    for saved_mode in ('practice', 'exam'):
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 2, 0, 4)
        line = QHBoxLayout()
        summary = QLabel()
        summary.setTextFormat(Qt.TextFormat.PlainText)
        summary.setWordWrap(True)
        line.addWidget(summary, 1)
        resume = QPushButton(f'Resume {saved_mode}')
        resume.setAutoDefault(False)
        line.addWidget(resume)
        row_layout.addLayout(line)
        progress = QProgressBar()
        progress.setObjectName('examProgress')
        progress.setFixedHeight(4)
        progress.setTextVisible(False)
        progress.setAccessibleName(f'{saved_mode.title()} progress')
        row_layout.addWidget(progress)
        detail = QLabel()
        detail.setObjectName('subtle')
        detail.setWordWrap(True)
        row_layout.addWidget(detail)
        pending_layout.addWidget(row)
        pending_rows[saved_mode] = row, summary, progress, detail

        def choose_resume(_checked=False, saved_mode=saved_mode):
            nonlocal resume_selection
            resume_selection = pending_sessions.get(saved_mode)
            if resume_selection is not None:
                dialog.accept()

        resume.clicked.connect(choose_resume)
    form.addRow('Unfinished sessions', pending_panel)
    form.setRowVisible(pending_panel, False)

    bank_panel = QWidget()
    bank_layout = QVBoxLayout(bank_panel)
    bank_layout.setContentsMargins(0, 0, 0, 0)
    bank_layout.setSpacing(4)
    bank_summary = QLabel()
    bank_summary.setAccessibleName('Question bank summary')
    bank_summary.setWordWrap(True)
    bank_layout.addWidget(bank_summary)
    bank_detail = QLabel()
    bank_detail.setObjectName('subtle')
    bank_detail.setWordWrap(True)
    bank_layout.addWidget(bank_detail)
    manage_excluded = QPushButton('Manage excluded questions…')
    manage_excluded.setAutoDefault(False)
    bank_layout.addWidget(manage_excluded, 0, Qt.AlignmentFlag.AlignLeft)
    form.addRow('Question bank', bank_panel)
    form.setRowVisible(bank_panel, False)

    rules = add_rule_controls(form, layout)
    # Keep rule descriptions close to their controls when the viewport grows.
    layout.addStretch()
    question_order = rules['question_order']
    apply_rules(rules, settings.default_rules)
    preset = add_presets(dialog, form, settings, rules)

    def selected_deck():
        return scoped_deck if decks is None else decks_by_id.get(decks.currentData())

    def deck_scope():
        selected = selected_deck()
        if selected is None:
            return []
        return scope_for(selected)

    def mapping_store():
        try:
            return MappingStore(profile_directory)
        except (OSError, ValueError):
            showInfo('Assessment Mode could not read the field mappings file for this profile.')
            return None

    def save_mapping(store, note, mapping):
        try:
            store.save(note.mid, mapping)
        except OSError:
            showInfo('Assessment Mode could not save the field mapping.')

    def manage_mappings():
        ids = deck_scope()
        if not ids:
            return
        store = mapping_store()
        if store is None:
            return
        placeholders = ','.join('?' for _ in ids)
        rows = collection.db.all(
            f'SELECT MIN(notes.id) FROM notes JOIN cards ON cards.nid = notes.id '
            f'WHERE cards.did IN ({placeholders}) GROUP BY notes.mid', *ids,
        )
        notes = [collection.get_note(row[0]) for row in rows]
        if not notes:
            showInfo('No note types found in the selected decks.', parent=dialog)
            return
        notes.sort(key=lambda note: note.note_type()['name'].casefold())
        names = [note.note_type()['name'] for note in notes]
        name, accepted = QInputDialog.getItem(
            dialog, 'Field mappings', 'Note type', names, 0, False,
        )
        if not accepted:
            return
        note = notes[names.index(name)]
        fields = list(note.keys())
        stored = store.get(note.mid)
        initial = stored if valid_mapping(stored, fields) else (known_mapping(fields) or suggested_mapping(fields))
        mapping = edit_mapping(dialog, note, initial or {}, settings.accent)
        if mapping is not None:
            save_mapping(store, note, mapping)
            refresh_bank()

    edit_mappings = QPushButton('Review field mapping…')
    edit_mappings.setAutoDefault(False)
    edit_mappings.setToolTip('Change how question and answer fields are read for a note type.')
    edit_mappings.clicked.connect(manage_mappings)
    go = QPushButton()
    deck_ready = False

    def update_bank_label():
        if counts is None:
            bank_summary.setText('Question count unavailable')
            bank_detail.clear()
            return
        strict = mode.checkedId() == 1
        def accessible(kind):
            return counts[kind] - (counts['excluded_' + kind] if strict else 0)
        bank_summary.setText(f'{accessible("compatible")} available questions')
        parts = []
        if counts['excluded']:
            text = 'manually excluded' if strict else 'excluded from exams (available in practice)'
            parts.append(f'{counts["excluded"]} {text}')
        if accessible('incompatible'):
            parts.append(f'{accessible("incompatible")} incompatible')
        if accessible('unmapped'):
            parts.append(f'{accessible("unmapped")} need field mapping')
        bank_detail.setText(' · '.join(parts))
        bank_detail.setVisible(bool(parts))

    def refresh_bank():
        nonlocal counts
        selected = selected_deck()
        form.setRowVisible(bank_panel, selected is not None)
        counts = None
        if selected is not None:
            try:
                store = MappingStore(profile_directory)
                def existing_mapping(note):
                    fields = list(note.keys())
                    stored = store.get(note.mid)
                    return stored if valid_mapping(stored, fields) else known_mapping(fields) if stored is None else None
                counts = bank_counts(collection, deck_scope(), existing_mapping, exclusions.store.ids())
            except (OSError, sqlite3.Error, ValueError):
                pass
            update_bank_label()
        if dialog.isVisible():
            fit_setup()

    def manage_exclusions():
        selected = selected_deck()
        show_exclusions(dialog, deck_id=selected.id if selected else None)
        refresh_bank()

    manage_excluded.clicked.connect(manage_exclusions)

    def update_start_label():
        strict = mode.checkedId() == 1
        label = 'exam' if strict else 'practice'
        go.setText(f'Start new {label}' if label in pending_sessions else f'Start {label}')
        field_valid = question_order.currentData() != 'custom_field' or rules['order_field'].valid()
        go.setEnabled(deck_ready and field_valid)
        go.setToolTip('Select an available custom order field.' if not field_valid else '')
        update_bank_label()
        mode_hint.setText(
            'Answer in order without going back. Feedback appears after submission.' if strict else
            'Check each answer as you go and move freely between questions.'
        )

    mode.idClicked.connect(update_start_label)
    question_order.currentIndexChanged.connect(update_start_label)
    rules['order_field'].currentIndexChanged.connect(update_start_label)
    update_start_label()
    go.setDefault(True)
    has_selected_deck = False
    mode_chosen_without_deck = False
    preset_chosen_without_deck = False

    def track_preset_choice():
        nonlocal preset_chosen_without_deck
        if selected_deck() is None:
            preset_chosen_without_deck = True

    preset.currentIndexChanged.connect(track_preset_choice)

    def track_mode_choice():
        nonlocal mode_chosen_without_deck
        if selected_deck() is None:
            mode_chosen_without_deck = True

    mode.idClicked.connect(track_mode_choice)

    def update_deck_selection():
        nonlocal has_selected_deck, mode_chosen_without_deck, preset_chosen_without_deck, pending_sessions, deck_ready
        selected = selected_deck()
        deck_ready = selected is not None
        rules['order_field'].set_fields(field_names(collection, deck_scope()))
        edit_mappings.setEnabled(selected is not None)
        pending_sessions = {}
        if selected is not None:
            try:
                pending_sessions = pending_store.sessions(selected.id)
            except (OSError, sqlite3.Error, ValueError):
                showInfo('Assessment Mode could not read saved sessions.', parent=dialog)
                deck_ready = False
        form.setRowVisible(pending_panel, bool(pending_sessions))
        for saved_mode, (row, summary, progress, detail) in pending_rows.items():
            saved = pending_sessions.get(saved_mode)
            row.setVisible(saved is not None)
            if saved is not None:
                status = ' · Awaiting grading' if saved.state.get('reviewing') else ''
                summary.setText(f'{saved_mode.title()} · {saved.answered} of {saved.total} answered{status}')
                progress.setRange(0, saved.total)
                progress.setValue(saved.answered)
                progress.setAccessibleName(f'{saved_mode.title()}: {saved.answered} of {saved.total} answered')
                when = saved.local_date.strftime('%d %b %Y, %H:%M')
                remaining = saved.remaining
                timing = '' if remaining is None else f' · {ceil(remaining) // 60}:{ceil(remaining) % 60:02d} remaining'
                detail.setText(f'Last activity: {when}{timing}')
        if selected is None:
            refresh_bank()
            update_start_label()
            return
        values = settings.deck_rules(selected.id) if settings.remember_deck_enabled else {}
        # A remembered deck snapshot wins over global defaults. A deliberate
        # preset chosen before the first deck is respected.
        if has_selected_deck or (values and not preset_chosen_without_deck):
            preset.blockSignals(True)
            preset.setCurrentIndex(0)
            preset.blockSignals(False)
            apply_rules(rules, values or settings.default_rules)
        if not mode_chosen_without_deck:
            mode.button(1 if values.get('mode', settings.default_mode) == 'exam' else 0).setChecked(True)
        has_selected_deck = True
        mode_chosen_without_deck = False
        preset_chosen_without_deck = False
        refresh_bank()
        update_start_label()
        if dialog.isVisible():
            fit_setup()

    update_deck_selection()
    if initial_mode in ('practice', 'exam'):
        mode.button(1 if initial_mode == 'exam' else 0).setChecked(True)
        update_start_label()
    if decks is not None:
        decks.currentIndexChanged.connect(update_deck_selection)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    buttons.addButton(go, QDialogButtonBox.ButtonRole.AcceptRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    actions = QHBoxLayout()
    actions.addWidget(edit_mappings)
    actions.addStretch()
    actions.addWidget(buttons)
    outer.addLayout(actions)

    def fit_setup():
        # Keep the native action buttons outside the scroll area, even when
        # both saved sessions make setup taller than the available screen.
        width = max(600, dialog.width()) if dialog.isVisible() else 600
        available = dialog.screen().availableGeometry()
        width = min(width, available.width() - 24)
        content_width = width - 48 - setup_scroll.style().pixelMetric(
            setup_scroll.style().PixelMetric.PM_ScrollBarExtent)
        body_height = max(layout.sizeHint().height(), layout.totalHeightForWidth(content_width))
        setup_body.setMinimumHeight(body_height)
        desired = body_height + heading.sizeHint().height() + actions.sizeHint().height() + 64
        dialog.resize(width, min(desired, max(340, available.height() - 72)))

    rules['open_mode'].currentIndexChanged.connect(lambda _: fit_setup() if dialog.isVisible() else None)
    dialog.ensurePolished()
    fit_setup()
    if not dialog.exec():
        return

    selected = selected_deck()
    if selected is None:
        return
    attempt_mode = 'exam' if mode.checkedId() == 1 else 'practice'
    return _launch_assessment(
        collection, profile_directory, settings, pending_store, exclusions,
        selected, deck_scope(), attempt_mode, {**read_rules(rules), 'mode': attempt_mode},
        pending_sessions, resume_selection,
    )


def _launch_assessment(collection, profile_directory, settings, pending_store, exclusions,
                       selected, deck_ids, attempt_mode, attempt_rules,
                       pending_sessions, resume_selection=None):
    """Launch a new or resumed session, including retries that bypass setup."""
    if resume_selection is None:
        if (attempt_rules['question_order'] == 'custom_field' and
                attempt_rules['order_field'] not in field_names(collection, deck_ids)):
            showInfo('The selected custom order field is unavailable. Start a new assessment to choose another field.')
            return
        previous = pending_sessions.get(attempt_mode)
        if previous is not None and previous.has_progress:
            box = QMessageBox(mw)
            box.setWindowTitle(f'Start a new {attempt_mode}?')
            status = (f'{previous.answered} of {previous.total} questions answered' if previous.answered
                      else 'saved progress but no completed answers')
            box.setText(f'You have an unfinished {attempt_mode} with {status}. Starting a new {attempt_mode} will replace your saved progress.')
            replace_button = box.addButton(f'Start new {attempt_mode}', QMessageBox.ButtonRole.AcceptRole)
            cancel = box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(cancel)
            box.exec()
            if box.clickedButton() != replace_button:
                return
        try:
            store = MappingStore(profile_directory)
        except (OSError, ValueError):
            showInfo('Assessment Mode could not read the field mappings file for this profile.')
            return

        def mapping_for(note):
            fields = list(note.keys())
            stored = store.get(note.mid)
            stored_valid = valid_mapping(stored, fields)
            if stored_valid:
                return stored
            known = known_mapping(fields)
            if known is not None and stored is None:
                return known
            mapping = edit_mapping(mw, note, known or suggested_mapping(fields), settings.accent)
            if mapping is not None:
                try:
                    store.save(note.mid, mapping)
                except OSError:
                    showInfo('Assessment Mode could not save the field mapping.')
            return mapping

        order = attempt_rules['question_order']
        try:
            excluded_ids = exclusions.store.ids() if attempt_mode == 'exam' else set()
        except (OSError, sqlite3.Error):
            showInfo('Could not read excluded questions. No new exam was started.')
            return
        questions, skipped = load_questions(
            collection, deck_ids, mapping_for, order, excluded_note_ids=excluded_ids,
            order_field=attempt_rules['order_field'], order_direction=attempt_rules['order_direction'],
        )
        if not questions:
            showInfo('No compatible, non-excluded questions found.' if excluded_ids else 'No compatible questions found.')
            return
        exam_count = min(attempt_rules['count'], len(questions))
        if attempt_rules['mark_unit'] == 'answers' and attempt_rules['mark'] > exam_count:
            showInfo(f'The pass mark requires {attempt_rules["mark"]} correct answers, but only {exam_count} questions are available. '
                     'Choose a lower pass mark or a different question bank.')
            return
        if skipped:
            message = f'Skipped incompatible questions: {skipped}. Continue with {exam_count} questions?'
            if QMessageBox.question(mw, 'Available questions', message) != QMessageBox.StandardButton.Yes:
                return
    else:
        attempt_mode = resume_selection.mode
        attempt_rules = resume_selection.rules
        try:
            restored = resume_selection.restore()
        except (ValueError, TypeError, KeyError):
            showInfo('Assessment Mode could not restore the saved session.')
            return
        questions = restored.questions
        exam_count = len(questions)

    history = HistoryStore(profile_directory)
    strict = attempt_mode == 'exam'

    def record_attempt(session, elapsed):
        history.record(selected.id, selected.name, attempt_mode, session, elapsed, attempt_rules,
                       pending_token=pending.token)
        refresh_recent_assessments()

    def view_history(parent):
        return show_history(parent, deck_id=selected.id, mode=attempt_mode, launch_new=False)

    title = selected.name
    media_dir = collection.media.dir()
    while True:
        if resume_selection is not None:
            session = restored
            pending = resume_selection
        else:
            session = Session(
                questions, exam_count, pass_mark=attempt_rules['mark'],
                random_order=(attempt_rules['question_order'] == 'random'),
                recall=attempt_rules['recall'], shuffle_options=attempt_rules['shuffle_options'],
                pass_mark_unit=attempt_rules['mark_unit'],
                open_mode=attempt_rules.get('open_mode', 'auto'),
                allow_hints=attempt_rules.get('hints', 'practice') == 'always' or (not strict and attempt_rules.get('hints', 'practice') == 'practice'),
            )
            pending = PendingSession.new(selected.id, attempt_mode, attempt_rules, session)
        try:
            exam = ExamDialog(
                session, attempt_rules['minutes'], media_dir, title, attempt_rules['require_all'],
                settings.accent, strict=strict, record_attempt=record_attempt, view_history=view_history,
                pending_store=pending_store, pending=pending, resuming=resume_selection is not None,
                exclusions=exclusions,
            )
        except (OSError, sqlite3.Error, ValueError):
            showInfo('Assessment Mode could not save or restore the session. Any previous saved progress has been preserved.')
            return
        try:
            settings.remember_deck(selected.id, attempt_rules)
        except OSError:
            showInfo('Assessment Mode could not save the last-used settings for this deck.')
        result = exam.exec()
        requested = exam.requested_assessment
        exam.deleteLater()
        if requested is not None:
            return requested
        if result != TRY_AGAIN:
            break
        resume_selection = None
        questions = session.questions
        if strict:
            try:
                excluded_ids = exclusions.store.ids()
            except (OSError, sqlite3.Error):
                showInfo('Could not read excluded questions. No new exam was started.')
                break
            questions = [q for q in questions if exclusions.note_id(q) not in excluded_ids]
            exam_count = len(questions)
            if not exam_count or (attempt_rules['mark_unit'] == 'answers' and attempt_rules['mark'] > exam_count):
                showInfo('The remaining exam questions no longer satisfy the original settings. Start a new exam to choose new settings.')
                break


class ExamDialog(QDialog):
    MAX_CONTENT_WIDTH = 900
    LINKS_PER_PAGE = 24
    LINK_SPACING = 8
    LINK_WIDTH = 52
    MAX_LINK_COLUMNS = 12

    def __init__(self, session, minutes, media_dir, title='Assessment Mode', require_all=False, accent=DEFAULT_ACCENT, *,
                 strict=False, record_attempt=None, view_history=None, pending_store=None, pending=None, resuming=False, exclusions=None):
        super().__init__(mw)
        self.session = session
        self.title = title
        self.require_all = require_all
        self.strict = strict
        self.exclusions = exclusions
        self.record_attempt = record_attempt
        self.view_history = view_history
        self.requested_assessment = None
        self.accent = accent
        self.media_url = QUrl.fromLocalFile(str(Path(media_dir)) + '/')
        self.pending_store = pending_store
        self.pending = pending
        self.pending_ready = False
        self.save_failed = False
        state = pending.state if resuming else {}
        self.index = state.get('index', 0)
        if not 0 <= self.index < len(session.questions):
            raise ValueError('Invalid saved question position.')
        self.revealed = set(state.get('revealed', []))
        self.choice_drafts = {int(index): tuple(value) for index, value in state.get('choice_drafts', {}).items()}
        self.open_responses = {int(index): value for index, value in state.get('open_responses', {}).items()}
        self.open_draft = state.get('open_draft', '')
        self.practice_drafts = {int(index): value for index, value in state.get('practice_drafts', {}).items()}
        self.reviewing = state.get('reviewing', False)
        self.review_grades = {int(index): value for index, value in state.get('review_grades', {}).items()}
        self.saved_elapsed = max(0, state.get('elapsed', 0))
        self.frozen_elapsed = self.saved_elapsed if self.reviewing else None
        self.finishing = False
        self.confirmation = None
        self.flag_busy = False
        self.editing_note = False
        self.audio_position = None
        self.card_flags = {}
        self.include_mental_current = False
        self.question_links = []
        self.link_columns = 0
        self.setWindowTitle('Assessment Mode')
        self.resize(780, 720)
        self.setMinimumSize(480, 480)
        style_dialog(self, accent)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(0)
        self.content = QWidget()
        self.content.setObjectName('examContent')
        self.content.setMaximumWidth(self.MAX_CONTENT_WIDTH)
        self.content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        outer.addStretch(0)
        outer.addWidget(self.content, 1)
        outer.addStretch(0)

        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        header = QHBoxLayout()
        layout.addLayout(header)
        heading = QLabel(title)
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        heading.setObjectName('heading')
        header.addWidget(heading, 1)
        self.clock = QLabel()
        self.clock.setObjectName('timer')
        self.clock.setAccessibleName('Time remaining')
        self.clock.setVisible(bool(minutes))
        header.addWidget(self.clock)
        self.edit_card_button = QPushButton('Edit')
        self.edit_card_button.setAutoDefault(False)
        edit_key = QKeySequence('Ctrl+E').toString(QKeySequence.SequenceFormat.NativeText)
        self.edit_card_button.setToolTip(f'Edit the original note ({edit_key}; E when not typing).')
        self.edit_card_button.clicked.connect(self.edit_current_card)
        header.addWidget(self.edit_card_button)
        self.edit_card_button.setVisible(not self.strict)
        self.flag_button = QPushButton('Flag')
        self.flag_button.setAutoDefault(False)
        self.flag_menu = QMenu(self.flag_button)
        self.flag_button.setMenu(self.flag_menu)
        header.addWidget(self.flag_button)
        self.exclude_button = QPushButton('Exclude')
        self.exclude_button.setAutoDefault(False)
        self.exclude_button.setVisible(self.exclusions is not None and not self.strict)
        self.exclude_button.clicked.connect(self.toggle_exclusion)
        header.addWidget(self.exclude_button)
        self.hint_button = QPushButton('Hint')
        self.hint_button.setAutoDefault(False)
        self.hint_button.clicked.connect(self.request_hint)
        header.addWidget(self.hint_button)
        self.flag_choices = {}
        if mw is not None and mw.col is not None:
            self.card_flags = {flag.index: flag for flag in flags_for(mw)}
        self.add_flag_action(0, 'No flag')
        for flag in self.card_flags.values():
            self.add_flag_action(flag.index, flag.label)
        self.edit_shortcut = QShortcut(QKeySequence('E'), self)
        self.edit_shortcut.setAutoRepeat(False)
        self.edit_shortcut.activated.connect(self.edit_current_card)
        self.edit_modified = QShortcut(QKeySequence('Ctrl+E'), self)
        self.edit_modified.setAutoRepeat(False)
        self.edit_modified.activated.connect(self.edit_current_card)
        self.progress = QProgressBar()
        self.progress.setObjectName('examProgress')
        self.progress.setAccessibleName('Question position')
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setRange(0, len(session.questions))
        layout.addWidget(self.progress)

        question_header = QHBoxLayout()
        layout.addLayout(question_header)
        self.status = QLabel()
        self.status.setObjectName('subtle')
        question_header.addWidget(self.status)
        question_header.addStretch()
        self.instructions = QLabel()
        self.instructions.setObjectName('subtle')
        question_header.addWidget(self.instructions)

        self.scroll = QScrollArea()
        self.scroll.setObjectName('questions')
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setObjectName('rule')
        layout.addWidget(rule)

        navigation = QHBoxLayout()
        layout.addLayout(navigation)
        self.previous = QPushButton('Previous')
        self.previous.setObjectName('secondary')
        self.previous.clicked.connect(lambda: self.jump(self.index - 1))
        self.previous.setVisible(not strict)
        navigation.addWidget(self.previous)
        navigation.addStretch()
        self.assessment = {}
        for label, grade in [('Incorrect', False), ('Correct', True)]:
            button = QPushButton(label)
            button.setObjectName('secondary')
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setToolTip(f'{label} ({2 if grade else 1})')
            button.clicked.connect(lambda _, value=grade: self.self_grade(value))
            navigation.addWidget(button)
            self.assessment[grade] = button
        self.skip = QPushButton('Skip question')
        self.skip.setObjectName('secondary')
        self.skip.setAutoDefault(False)
        self.skip.clicked.connect(self.skip_question)
        navigation.addWidget(self.skip)
        self.next = QPushButton('Next question')
        self.next.setObjectName('primary')
        self.next.setAutoDefault(False)
        self.next.clicked.connect(self.advance)
        navigation.addWidget(self.next)
        self.finish_label = 'Finish exam' if self.strict else 'Finish practice'
        self.submit = QPushButton(self.finish_label)
        self.submit.setObjectName('secondary')
        self.submit.setAutoDefault(False)
        self.submit.clicked.connect(lambda: self.confirm_finish())
        navigation.addWidget(self.submit)
        self.previous.setAutoDefault(False)

        grid_body = QWidget()
        grid_body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.question_grid = QGridLayout(grid_body)
        self.question_grid.setContentsMargins(0, 0, 0, 0)
        self.question_grid.setSpacing(self.LINK_SPACING)
        layout.addWidget(grid_body)
        grid_body.setVisible(not strict)
        for offset in range(0 if strict else min(self.LINKS_PER_PAGE, len(session.questions))):
            link = QPushButton()
            link.setObjectName('questionLink')
            link.setAutoDefault(False)
            link.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
            link.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            link.setFixedHeight(32)
            link.clicked.connect(lambda _, offset=offset: self.jump(self.page_start() + offset))
            self.question_links.append(link)
        self.fit_question_grid()
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.answer_count = QLabel()
        self.answer_count.setObjectName('subtle')
        footer.addWidget(self.answer_count)
        footer.addStretch()
        self.position = QSpinBox()
        self.position.setAccessibleName('Go to question')
        self.position.setRange(1, len(session.questions))
        self.position.setKeyboardTracking(False)
        self.position.valueChanged.connect(lambda value: self.jump(value - 1))
        if not strict and len(session.questions) > self.LINKS_PER_PAGE:
            footer.addWidget(QLabel('Go to question'))
            footer.addWidget(self.position)
        else:
            self.position.hide()

        self.option_shortcuts = []
        for index, digit in enumerate('1234567890'):
            shortcut = QShortcut(QKeySequence(digit), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda option=index: self.select_option(option))
            self.option_shortcuts.append(shortcut)
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.enter)
            modified = QShortcut(QKeySequence(Qt.KeyboardModifier.ControlModifier | key), self)
            modified.setAutoRepeat(False)
            modified.activated.connect(self.submit_open_answer)

        self.started_at = time.monotonic() - self.saved_elapsed
        self.deadline = self.started_at + minutes * 60 if minutes else None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.checkpoint_timer = QTimer(self)
        self.checkpoint_timer.timeout.connect(self.save_progress)
        self.render()
        if self.pending is not None:
            if resuming:
                self.pending_store.save(self.pending, self.progress_state())
            else:
                self.pending_store.begin(self.pending, self.progress_state())
            self.pending_ready = True
            if not self.reviewing:
                self.checkpoint_timer.start(5000)
        if self.deadline is not None and not self.reviewing:
            self.timer.start(200)
        if self.reviewing:
            self.content.setEnabled(False)

    def exec(self):
        if self.reviewing or (self.deadline is not None and time.monotonic() >= self.deadline):
            QTimer.singleShot(0, self.finish)
        return super().exec()

    def elapsed_seconds(self):
        if self.frozen_elapsed is not None:
            return self.frozen_elapsed
        stopped_at = time.monotonic()
        if self.deadline is not None:
            stopped_at = min(stopped_at, self.deadline)
        return max(0, stopped_at - self.started_at)

    def progress_state(self):
        return {
            'index': self.index, 'responses': self.session.responses,
            'revealed': sorted(self.revealed), 'choice_drafts': self.choice_drafts,
            'open_responses': self.open_responses,
            'open_draft': self.answer_input.toPlainText() if self.answer_input is not None else '',
            'elapsed': self.elapsed_seconds(), 'reviewing': self.reviewing,
            'review_grades': self.review_grades, 'hint_levels': self.session.hint_levels,
            'practice_drafts': self.practice_drafts,
        }

    def save_progress(self, *, force=False):
        if not self.pending_ready or (self.finishing and not force):
            return True
        try:
            self.pending_store.save(self.pending, self.progress_state())
        except (OSError, sqlite3.Error, ValueError):
            if not self.save_failed or force:
                self.save_failed = True
                showInfo('Assessment Mode could not save your latest progress. Please try again before leaving.', parent=self)
            return False
        self.save_failed = False
        return True

    def reject(self):
        if not self.pending_ready or self.finishing:
            stop_audio()
            return super().reject()
        self.timer.stop()
        self.checkpoint_timer.stop()
        box = QMessageBox(self)
        label = 'exam' if self.strict else 'practice'
        box.setWindowTitle(f'Leave {label}?')
        box.setText('Save your progress and resume this session later?')
        save = box.addButton('Save & exit', QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton('Discard progress', QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked in (save, discard) and self.exit_attempt(discard=clicked == discard):
            return
        self.checkpoint_timer.start(5000)
        if self.deadline is not None:
            self.timer.start(200)
            self.tick()

    def exit_attempt(self, *, discard=False):
        if not self.pending_ready:
            return False
        if discard:
            try:
                self.pending_store.discard(self.pending.token)
            except (OSError, sqlite3.Error):
                showInfo('Assessment Mode could not discard the saved session.', parent=self)
                return False
        elif not self.save_progress(force=True):
            return False
        self.timer.stop()
        self.checkpoint_timer.stop()
        stop_audio()
        self.pending_ready = False
        super().reject()
        return True

    def add_flag_action(self, index, label):
        sequence = QKeySequence(f'Ctrl+{index}')
        action = QAction(flag_icon(self.card_flags.get(index)), label + '\t' + sequence.toString(QKeySequence.SequenceFormat.NativeText), self.flag_menu)
        action.setCheckable(True)
        action.triggered.connect(lambda _, flag=index: self.flag_current_card(flag))
        self.flag_menu.addAction(action)
        self.flag_choices[index] = action
        shortcut = QShortcut(sequence, self)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(lambda flag=index: self.flag_current_card(flag))

    def current_card(self):
        return get_card(mw.col if mw is not None else None, self.session.questions[self.index].card_id)

    def update_card_actions(self):
        card = self.current_card()
        available = card is not None
        flag = card.user_flag() if available else 0
        can_edit = available and not self.strict
        self.edit_card_button.setEnabled(can_edit)
        self.edit_shortcut.setEnabled(can_edit and self.answer_input is None)
        self.edit_modified.setEnabled(can_edit)
        self.flag_button.setEnabled(available and not self.flag_busy)
        self.flag_button.setIcon(flag_icon(self.card_flags.get(flag)))
        label = self.card_flags[flag].label if flag in self.card_flags else 'No flag'
        self.flag_button.setToolTip(f'Flag card: {label}')
        self.flag_button.setAccessibleName(f'Flag card: {label}')
        self.update_exclusion_action()
        for index, action in self.flag_choices.items():
            action.setChecked(index == flag)
            action.setEnabled(available and not self.flag_busy)

    def update_exclusion_action(self):
        if self.exclusions is None or self.strict:
            return
        question = self.session.questions[self.index]
        try:
            excluded = self.exclusions.is_excluded(question)
            self.exclude_button.setEnabled(self.exclusions.note_id(question) is not None)
        except (OSError, sqlite3.Error):
            self.exclude_button.setEnabled(False)
            return
        self.exclude_button.setText('Restore' if excluded else 'Exclude')
        self.exclude_button.setAccessibleName('Restore to exams' if excluded else 'Exclude from exams')
        self.exclude_button.setToolTip('Restore this note to future exams.' if excluded else
                                       'Exclude this note from future exams. It stays available in Practice.')

    def toggle_exclusion(self):
        if self.strict or self.finishing or self.exclusions is None:
            return
        try:
            self.exclusions.toggle(self.session.questions[self.index])
        except (OSError, sqlite3.Error, ValueError):
            showInfo('Could not update the excluded question.', parent=self)
        self.update_exclusion_action()

    def flag_current_card(self, desired_flag):
        if self.finishing or self.flag_busy:
            return
        card = self.current_card()
        if card is None:
            return
        flag = 0 if desired_flag == card.user_flag() else desired_flag
        self.flag_busy = True
        self.update_card_actions()

        def complete(*_):
            if sip.isdeleted(self):
                return
            self.flag_busy = False
            self.update_card_actions()

        def failure(error):
            complete()
            if not sip.isdeleted(self):
                showInfo(f'Could not change the flag: {error}', parent=self)

        set_card_flag(parent=self, card_ids=[card.id], flag=flag).success(complete).failure(failure).run_in_background()

    def edit_current_card(self):
        if self.finishing or self.strict or self.reviewing or self.editing_note:
            return
        card = self.current_card()
        if card is None or not self.save_progress(force=True):
            return
        self.editing_note = True
        paused_at = time.monotonic()
        timer_active = self.timer.isActive()
        checkpoint_active = self.checkpoint_timer.isActive()
        self.timer.stop()
        self.checkpoint_timer.stop()
        stop_audio()
        try:
            edit_note(self, mw.col, card.nid)
        finally:
            paused = time.monotonic() - paused_at
            self.started_at += paused
            if self.deadline is not None:
                self.deadline += paused
            self.editing_note = False
            self.update_card_actions()
            if timer_active:
                self.timer.start(200)
                self.tick()
            if checkpoint_active:
                self.checkpoint_timer.start(5000)
            self.save_progress(force=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_question_grid()

    def fit_question_grid(self):
        if not self.question_links:
            return
        margins = self.layout().contentsMargins()
        available = min(self.MAX_CONTENT_WIDTH, self.contentsRect().width() - margins.left() - margins.right())
        fitting = max(1, (available + self.LINK_SPACING) // (self.LINK_WIDTH + self.LINK_SPACING))
        columns = min(fitting, self.MAX_LINK_COLUMNS, len(self.question_links))
        if columns == self.link_columns:
            return
        for column in range(max(self.link_columns, columns)):
            self.question_grid.setColumnStretch(column, int(column < columns))
        for index, link in enumerate(self.question_links):
            self.question_grid.removeWidget(link)
            row, column = divmod(index, columns)
            self.question_grid.addWidget(link, row, column)
        self.link_columns = columns
        self.question_grid.parentWidget().updateGeometry()

    def enter(self):
        if self.position.hasFocus():
            self.position.interpretText()
        elif not self.next.isHidden() and self.next.isEnabled():
            self.next.click()

    def submit_open_answer(self):
        if self.answer_input is not None and self.next.isEnabled():
            self.next.click()

    def skip_question(self):
        if not self.strict:
            self.jump(self.index + 1)
        elif self.choice_group is None and not self.require_all and (self.answer_input is None or not self.answer_input.toPlainText().strip()):
            if self.index == len(self.session.questions) - 1:
                self.confirm_finish()
            else:
                self.index += 1
                self.render()

    def select_option(self, index):
        if self.position.hasFocus():
            return
        if self.choice_group is not None:
            button = self.choice_group.button(index)
            if button is not None and button.isEnabled():
                button.click()
        elif self.index in self.revealed and self.index not in self.session.responses and index < 2:
            self.assessment[bool(index)].click()

    def advance(self):
        if self.strict:
            if self.require_all and self.choice_group is not None and self.index not in self.session.responses:
                return
            if self.index == len(self.session.questions) - 1:
                self.confirm_finish(include_mental=self.choice_group is None)
                return
            if self.choice_group is None:
                self.open_responses[self.index] = self.answer_input.toPlainText().strip() if self.answer_input is not None else ''
            self.index += 1
            self.render()
        elif self.choice_group is None and self.index not in self.revealed:
            self.reveal()
        elif self.choice_group is None and self.index not in self.session.responses:
            return
        elif self.choice_group is not None and self.index not in self.session.responses:
            selected = self.choice_drafts.pop(self.index, None)
            if selected:
                self.session.responses[self.index] = selected
                scroll_position = self.scroll.verticalScrollBar().value()
                self.render()
                self.scroll.verticalScrollBar().setValue(scroll_position)
        elif self.index < len(self.session.questions) - 1:
            self.jump(self.index + 1)
        elif self.require_all and len(self.session.responses) < len(self.session.questions):
            self.jump(next(index for index in range(len(self.session.questions)) if index not in self.session.responses))
        else:
            self.confirm_finish()

    def page_start(self):
        return self.index // self.LINKS_PER_PAGE * self.LINKS_PER_PAGE

    def update_progress(self):
        total = len(self.session.questions)
        answered = len(set(self.session.responses) | (set(self.open_responses) if self.strict else set()))
        self.progress.setValue(self.index + 1)
        self.answer_count.setText(f'{answered} answered · {total - answered} remaining')
        for offset, link in enumerate(self.question_links):
            index = self.page_start() + offset
            link.setVisible(index < total)
            if index >= total:
                continue
            current = index == self.index
            response = self.session.responses.get(index)
            status = 'unanswered'
            if response is not None:
                status = 'correct' if self.session.grade(index, response) else 'incorrect'
            number = str(index + 1)
            link.setText(number)
            compact = len(number) > 3
            name = f'Question {index + 1}, {status}'
            if current:
                name += ', current question'
            link.setAccessibleName(name)
            link.setToolTip(name)
            if (link.property('current'), link.property('grade'), link.property('compact')) != (current, status, compact):
                link.setProperty('current', current)
                link.setProperty('grade', status)
                link.setProperty('compact', compact)
                link.style().unpolish(link)
                link.style().polish(link)
        self.update_navigation()
        self.save_progress()

    def update_navigation(self):
        recall = self.choice_group is None
        revealed = self.index in self.revealed
        last = self.index == len(self.session.questions) - 1
        response = self.session.responses.get(self.index)
        if self.strict:
            can_skip = self.choice_group is None and not self.require_all
            self.skip.setVisible(can_skip)
            self.skip.setEnabled(can_skip and (self.answer_input is None or not self.answer_input.toPlainText().strip()))
            self.skip.setText('Skip and finish' if last else 'Skip question')
            for button in self.assessment.values():
                button.hide()
            can_advance = not self.require_all or self.choice_group is None or response is not None
            self.next.setText(self.finish_label if last else 'Next question')
            self.next.setEnabled(can_advance)
            shortcut = '⌘ Enter' if sys.platform == 'darwin' else 'Ctrl+Enter'
            self.next.setToolTip((shortcut if self.answer_input is not None else 'Enter') if can_advance else 'Answer this question to continue.')
            self.submit.setVisible(not last and not self.require_all)
            return
        incomplete = len(self.session.responses) < len(self.session.questions)
        reveal = recall and not revealed
        verify = not recall and response is None
        needs_grade = recall and revealed and response is None
        for grade, button in self.assessment.items():
            button.setVisible(needs_grade)
            button.setChecked(False)
            button.setEnabled(needs_grade)
        self.next.setVisible(not needs_grade)
        self.skip.setVisible((reveal or verify) and not self.require_all and not last)
        can_advance = bool(self.choice_drafts.get(self.index)) if verify else (
            reveal or not self.require_all or response is not None
        )
        self.next.setEnabled(can_advance and not needs_grade)
        blocked_hint = 'Select an answer first.' if verify else 'Answer this question to continue.'
        self.next.setToolTip('Enter' if can_advance else blocked_hint)
        if reveal:
            label = 'Reveal answer'
        elif verify:
            label = 'Verify answer'
        elif not last:
            label = 'Next question'
        elif self.require_all and incomplete:
            label = 'Go to unanswered' if response is not None else self.finish_label
        else:
            label = self.finish_label
        self.next.setText(label)
        self.submit.setVisible(needs_grade or label != self.finish_label)
        self.submit.setEnabled(not self.require_all or not incomplete)
        self.submit.setToolTip('Answer every question before submitting.' if not self.submit.isEnabled() else '')

    def tick(self):
        if self.deadline is None or self.reviewing:
            return
        remaining = max(0, ceil(self.deadline - time.monotonic()))
        self.clock.setText(f'{remaining // 60}:{remaining % 60:02d}')
        if remaining == 0 and (self.pending is None or self.pending_ready):
            self.finish()

    def field(self, html, size=15, weight=QFont.Weight.Normal, *, centered=False):
        field = FieldView(strip_audio(html), self.media_url, size, weight, centered=centered)
        field.setObjectName('examField')
        return field

    def audio_button(self, layout, tags, label='Play audio', *, centered=False):
        if not tags:
            return
        button = QPushButton('▶ ' + label)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: play_audio(tags))
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft)

    def audio_field(self, layout, html, size=15, weight=QFont.Weight.Normal, *, centered=False, label='Play audio'):
        clean, tags = extract_audio(html)
        if clean.strip():
            layout.addWidget(self.field(clean, size, weight, centered=centered))
        self.audio_button(layout, tags, label, centered=centered)
        return tags

    def autoplay(self, position, prompt_tags, answer_tags):
        previous = self.audio_position
        if previous == position:
            return
        self.audio_position = position
        tags = answer_tags if previous is not None and previous[0] == position[0] else prompt_tags + answer_tags
        if not tags and previous is None:
            return
        def play_if_current():
            if not sip.isdeleted(self) and self.isVisible() and not self.finishing and self.audio_position == position:
                stop_audio()
                play_audio(tags)
        QTimer.singleShot(0, play_if_current)

    @staticmethod
    def short_open_field(html):
        # Let long prose and structured content retain a conventional reading edge.
        text = QTextDocumentFragment.fromHtml(strip_audio(html)).toPlainText().strip()
        return (
            len(text) <= 100 and text.count('\n') <= 1
            and not re.search(r'<\s*(?:table|ol|ul|pre|blockquote)\b', html, re.IGNORECASE)
        )

    def render(self):
        self.choice_group = None
        self.answer_input = None
        self.instructions.setToolTip('')
        body = QWidget()
        body.setObjectName('questionBody')
        layout = QVBoxLayout(body)
        layout.setContentsMargins(1, 3, 10, 10)
        layout.setSpacing(10)
        question = self.session.questions[self.index]
        open_question = not question.options or self.session.recall
        prompt_tags = self.audio_field(layout, question.prompt, 22, QFont.Weight.DemiBold,
                                       centered=open_question and self.short_open_field(question.prompt))
        answer_tags = []
        layout.addSpacing(4)
        if not open_question:
            self.render_options(question, layout)
        elif (self.session.open_mode == 'type' or (self.strict and self.session.open_mode != 'free')) and (self.strict or self.index not in self.revealed):
            self.instructions.setText('Open question')
            self.answer_input = QPlainTextEdit()
            self.answer_input.setAccessibleName('Your answer (optional)')
            self.answer_input.setPlaceholderText('Type your answer…')
            self.answer_input.setTabChangesFocus(True)
            self.answer_input.setFixedHeight(112)
            answer_panel = QWidget()
            answer_panel.setMaximumWidth(560)
            answer_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            answer_layout = QVBoxLayout(answer_panel)
            answer_layout.setContentsMargins(0, 0, 0, 0)
            answer_layout.setSpacing(6)
            label = QLabel('Your answer (optional)')
            label.setObjectName('subtle')
            answer_layout.addWidget(label)
            answer_layout.addWidget(self.answer_input)
            hint = QLabel('Leave blank and continue to answer mentally.' + (
                ' Skip to leave it unanswered.' if self.strict and not self.require_all else ''
            ))
            hint.setObjectName('subtle')
            hint.setWordWrap(True)
            hint.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            answer_layout.addWidget(hint)
            row = QHBoxLayout()
            row.addStretch(0)
            row.addWidget(answer_panel, 1)
            row.addStretch(0)
            layout.addLayout(row)
            self.answer_input.setPlainText(self.open_draft if self.strict else self.practice_drafts.get(self.index, ''))
            self.open_draft = ''
            if not self.strict:
                self.answer_input.textChanged.connect(self.save_practice_draft)
            self.answer_input.textChanged.connect(self.update_navigation)
            self.answer_input.textChanged.connect(self.save_progress)
        else:
            self.instructions.setText('Recall')
            if self.index in self.revealed:
                if self.index in self.open_responses:
                    typed = QLabel('Your answer: ' + (self.open_responses[self.index] or 'Answered mentally'))
                    typed.setTextFormat(Qt.TextFormat.PlainText)
                    typed.setWordWrap(True)
                    layout.addWidget(typed)
                answer_tags = self.audio_field(layout, '<hr>'.join(question.answers), 17,
                                               centered=all(self.short_open_field(answer) for answer in question.answers),
                                               label='Play answer audio')
                feedback = self.practice_feedback(question)
                if feedback is not None:
                    layout.addWidget(feedback)
        if self.session.allow_hints:
            custom, mask, eliminated, available = self.session.hints(self.index)
            if custom or mask or eliminated:
                panel = QFrame()
                panel.setObjectName('practiceFeedback')
                hint_layout = QVBoxLayout(panel)
                heading = QLabel(f'Hint · {self.session.hint_levels.get(self.index, 0)} used')
                heading.setObjectName('subtle')
                hint_layout.addWidget(heading)
                if custom:
                    self.audio_field(hint_layout, question.hint)
                if mask:
                    label = QLabel(' '.join(mask))
                    label.setTextFormat(Qt.TextFormat.PlainText)
                    label.setWordWrap(True)
                    label.setAccessibleName('Partial answer')
                    hint_layout.addWidget(label)
                if eliminated:
                    hint_layout.addWidget(QLabel(f'{len(eliminated)} incorrect option(s) eliminated'))
                layout.addWidget(panel)
            self.hint_button.setEnabled(available and not self.reviewing and not (
                not self.strict and (self.index in self.revealed or self.index in self.session.responses)))
            self.hint_button.setToolTip('Request the next hint' if self.hint_button.isEnabled() else 'No more hints available for this question')
        self.hint_button.setVisible(self.session.allow_hints)
        for shortcut in self.option_shortcuts:
            shortcut.setEnabled(self.answer_input is None)
        layout.addStretch()
        old_body = self.scroll.takeWidget()
        if old_body is not None:
            old_body.hide()
            old_body.deleteLater()
        self.scroll.setWidget(body)
        if self.answer_input is not None:
            self.answer_input.setFocus(Qt.FocusReason.OtherFocusReason)
        self.status.setText(f'Question {self.index + 1} of {len(self.session.questions)}')
        self.previous.setEnabled(self.index > 0)
        self.position.blockSignals(True)
        self.position.setValue(self.index + 1)
        self.position.blockSignals(False)
        self.update_progress()
        self.update_card_actions()
        self.autoplay((self.index, self.index in self.revealed), prompt_tags, answer_tags)
        self.tick()

    def render_options(self, question, layout):
        single = len(question.correct_indices) == 1
        binary = single and len(question.options) == 2
        media = [extract_audio(option) for option in question.options]
        labels = [QTextDocumentFragment.fromHtml(clean).toPlainText().strip() for clean, _ in media] if binary else []
        boolean = boolean_options(labels) if binary and not any(tags for _, tags in media) else None
        instructions = boolean[0] if boolean else 'Select one answer' if single else 'Select all that apply'
        self.instructions.setText(instructions + (' · Generated options' if question.generated else ''))
        self.instructions.setToolTip('Automatically generated distractors may be ambiguous or unrelated.' if question.generated else '')
        group = QButtonGroup(layout.parentWidget())
        self.choice_group = group
        group.setExclusive(single)
        choices = QHBoxLayout() if binary else QVBoxLayout()
        choices.setSpacing(0)
        layout.addLayout(choices)
        verified = not self.strict and self.index in self.session.responses
        responses = self.session.responses if self.strict or verified else self.choice_drafts
        selected = responses.get(self.index, ())
        eliminated = set(self.session.hints(self.index)[2]) if self.session.allow_hints and not verified else set()
        for index, (option, tags) in enumerate(media):
            if index:
                choices.addSpacing(10)
            if boolean:
                card = AnswerCard(labels[index], symbol=boolean[1][index])
            else:
                prefix = f'{chr(65 + index)}.' if index < 26 else f'{index + 1}.'
                card = AnswerCard(prefix, self.field(option), single, binary=binary)
            if verified:
                card.setEnabled(False)
                if index in question.correct_indices:
                    card.show_result(True)
                elif index in selected:
                    card.show_result(False)
            elif index in eliminated:
                card.setEnabled(False)
                card.setToolTip('Eliminated by hint')
                card.setAccessibleName(card.accessibleName() + ', eliminated')
                card.setProperty('eliminated', True)
                marker = QLabel('Eliminated')
                marker.setObjectName('subtle')
                card.layout().addWidget(marker)
            elif index < 10:
                card.setToolTip(f'Keyboard shortcut: {"1234567890"[index]}')
            group.addButton(card, index)
            card.setChecked(index in selected)
            if tags and index not in eliminated:
                column = QVBoxLayout()
                column.setSpacing(4)
                column.addWidget(card)
                self.audio_button(column, tags, f'Play option {chr(65 + index) if index < 26 else index + 1} audio')
                choices.addLayout(column, 1 if binary else 0)
            else:
                choices.addWidget(card, 1 if binary else 0)
        if verified:
            feedback = self.practice_feedback(question)
            if feedback is not None:
                layout.addWidget(feedback)
            return
        group.buttonClicked.connect(lambda _: self.record_options(group))
        clear = QPushButton('Clear answer')
        clear.setObjectName('secondary')
        clear.setAutoDefault(False)
        clear.setEnabled(bool(selected))
        clear.clicked.connect(self.clear_answer)
        group.buttonClicked.connect(lambda _: clear.setEnabled(self.index in responses))
        layout.addWidget(clear, 0, Qt.AlignmentFlag.AlignRight)

    def practice_feedback(self, question):
        if self.strict:
            return None
        fields = [
            (label, html) for label, html in (('Explanation', question.explanation), ('Source', question.source))
            if html and (QTextDocumentFragment.fromHtml(strip_audio(html)).toPlainText().strip() or extract_audio(html)[1])
        ]
        if not fields:
            return None
        panel = QFrame()
        panel.setObjectName('practiceFeedback')
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(5)
        for label, html in fields:
            heading = QLabel(label)
            heading.setObjectName('subtle')
            layout.addWidget(heading)
            self.audio_field(layout, html, 15 if label == 'Explanation' else 13)
        return panel

    def record_options(self, group):
        responses = self.session.responses if self.strict else self.choice_drafts
        selected = tuple(group.id(button) for button in group.buttons() if button.isChecked())
        if selected:
            responses[self.index] = selected
        else:
            responses.pop(self.index, None)
        self.update_progress()
        self.tick()

    def clear_answer(self):
        responses = self.session.responses if self.strict else self.choice_drafts
        responses.pop(self.index, None)
        self.render()

    def save_practice_draft(self):
        if self.answer_input is not None:
            self.practice_drafts[self.index] = self.answer_input.toPlainText()

    def request_hint(self):
        if self.reviewing or self.finishing or (not self.strict and (
            self.index in self.revealed or self.index in self.session.responses)):
            return
        if not self.session.request_hint(self.index):
            return
        if self.answer_input is not None:
            if self.strict:
                self.open_draft = self.answer_input.toPlainText()
            else:
                self.save_practice_draft()
        eliminated = set(self.session.hints(self.index)[2])
        responses = self.session.responses if self.strict else self.choice_drafts
        if eliminated and self.index in responses:
            remaining = tuple(i for i in responses[self.index] if i not in eliminated)
            if remaining:
                responses[self.index] = remaining
            else:
                responses.pop(self.index)
        position = self.scroll.verticalScrollBar().value()
        self.render()
        self.scroll.verticalScrollBar().setValue(position)
        self.save_progress(force=True)

    def reveal(self):
        if self.answer_input is not None:
            self.open_responses[self.index] = self.answer_input.toPlainText().strip()
        self.revealed.add(self.index)
        self.render()

    def self_grade(self, grade):
        if self.strict or self.choice_group is not None or self.index not in self.revealed or self.index in self.session.responses:
            return
        self.session.responses[self.index] = grade
        self.update_progress()
        self.tick()
        if not self.finishing:
            self.advance()

    def jump(self, index):
        if not self.strict and 0 <= index < len(self.session.questions) and index != self.index:
            self.index = index
            self.render()

    def confirm_finish(self, *, include_mental=False):
        if self.finishing or self.confirmation is not None:
            return
        answered = len(set(self.session.responses) | (set(self.open_responses) if self.strict else set()))
        if self.strict and self.choice_group is None and (include_mental or (self.answer_input is not None and self.answer_input.toPlainText().strip())):
            answered += 1
        if self.require_all and answered < len(self.session.questions):
            return
        box = QMessageBox(self)
        box.setWindowTitle(self.finish_label)
        remaining = len(self.session.questions) - answered
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setEscapeButton(box.button(QMessageBox.StandardButton.No))
        self.finish_save = self.finish_discard = None
        if remaining:
            box.setText(f'{remaining} unanswered question{"s" if remaining != 1 else ""}. Finish anyway?')
            box.setInformativeText('Unanswered questions count toward the total score but receive no points.')
            box.button(QMessageBox.StandardButton.Yes).setText('Finish anyway')
            box.button(QMessageBox.StandardButton.No).setText('Cancel')
            if self.pending_ready:
                self.finish_save = box.addButton('Save & exit', QMessageBox.ButtonRole.ActionRole)
                self.finish_discard = box.addButton('Discard progress', QMessageBox.ButtonRole.DestructiveRole)
        else:
            box.setText('Submit your answers?')
        box.finished.connect(self.confirmation_closed)
        self.confirmation = box
        self.include_mental_current = include_mental
        box.open()

    def confirmation_closed(self, result):
        clicked = self.confirmation.clickedButton()
        self.confirmation.deleteLater()
        self.confirmation = None
        if self.finishing:
            return
        if clicked is not None and clicked in (self.finish_save, self.finish_discard):
            self.exit_attempt(discard=clicked == self.finish_discard)
        elif result == QMessageBox.StandardButton.Yes:
            self.finish(submitted=True, include_mental=self.include_mental_current)

    def finish(self, *, submitted=False, include_mental=False):
        if self.finishing:
            return
        self.finishing = True
        stop_audio()
        self.timer.stop()
        self.checkpoint_timer.stop()
        if self.confirmation is not None:
            self.confirmation.reject()
        self.frozen_elapsed = self.elapsed_seconds()
        elapsed = int(self.frozen_elapsed)
        if self.strict and not self.reviewing and self.choice_group is None:
            answer = self.answer_input.toPlainText().strip() if self.answer_input is not None else ''
            if (submitted and include_mental) or answer:
                self.open_responses[self.index] = answer
        self.reviewing = True
        self.save_progress(force=True)
        if self.strict and self.open_responses:
            def save_grades(grades):
                self.review_grades = dict(grades)
                self.save_progress(force=True)

            review = OpenAnswerReviewDialog(
                self, self.session, self.open_responses, self.media_url, self.accent,
                initial_grades=self.review_grades, on_grades_changed=save_grades if self.pending_ready else None,
            )
            completed = review.exec() == QDialog.DialogCode.Accepted
            review.deleteLater()
            if not completed:
                self.save_progress(force=True)
                self.accept()
                return
        recorded = True
        if self.record_attempt is not None:
            try:
                self.record_attempt(self.session, elapsed)
            except (OSError, sqlite3.Error, ValueError):
                recorded = False
                showInfo('Assessment Mode could not save this attempt to history. You can resume the saved session to try again.', parent=self)
        self.pending_ready = False
        result = ResultsDialog(
            self, self.session, self.title, elapsed, self.media_url, self.accent,
            open_responses=self.open_responses, view_history=self.view_history, exclusions=self.exclusions,
        )
        retry = result.exec() == TRY_AGAIN
        self.requested_assessment = result.requested_assessment
        result.deleteLater()
        if retry and recorded:
            self.done(TRY_AGAIN)
        else:
            self.accept()


def add_overview_assessment_button(overview, content):
    button = overview.mw.button(COMMAND, LABEL, id=BUTTON_ID)
    content.table, inserted = insert_button(content.table, button)
    overview._assessment_button_inserted = inserted


def overview_assessment_message(handled, message, context):
    if handled[0] or message != COMMAND or not isinstance(context, Overview):
        return handled
    if context.mw.col is not None:
        start(initial_deck_id=context.mw.col.decks.get_current_id())
    return True, None


def add_overview_fallback(link_handler, links):
    # Anki renders the content before the bottom bar. The completed-deck
    # screen has no Study Now button and skips overview_will_render_content.
    # In that case (or if another add-on changes the markup) retain access
    # via the bottom bar.
    overview = getattr(link_handler, '__self__', None)
    if getattr(overview, '_assessment_button_inserted', False):
        overview._assessment_button_inserted = False
        return link_handler

    position = next((index + 1 for index, link in enumerate(links) if link[1] == 'studymore'), len(links))
    links.insert(position, ['', COMMAND, LABEL])

    def handle_link(url):
        if url == COMMAND:
            if mw.col is not None:
                start(initial_deck_id=mw.col.decks.get_current_id())
            return True
        return link_handler(url)

    return handle_link


def add_recent_assessments(deck_browser, content):
    """Append to Anki's normal deck-browser stats, preserving other add-ons."""
    window = deck_browser.mw
    if window.col is None or f'id="{SECTION_ID}"' in content.stats:
        return
    try:
        profile = window.pm.profileFolder()
        if not ExamSettings(profile).show_recent_assessments:
            return
        recent = HistoryStore(profile).recent_attempts(RECENT_LIMIT)
        decks = {deck.id: deck.name for deck in window.col.decks.all_names_and_ids()}
        content.stats += render_recent_assessments(recent, decks)
    except (OSError, sqlite3.Error, ValueError):
        # A history storage problem must never prevent Anki from showing decks.
        return


def refresh_recent_assessments():
    # When an assessment finishes from another screen, the deck-browser hook
    # will read the latest history the next time the user opens the deck list.
    if mw.col is not None and getattr(mw, 'state', None) == 'deckBrowser':
        mw.deckBrowser.refresh()


def recent_assessment_message(handled, message, context):
    if handled[0] or not isinstance(context, DeckBrowser):
        return handled
    if message == HISTORY_COMMAND:
        show_history()
    elif message == NEW_COMMAND:
        start()
    elif message.startswith(RETRY_PREFIX):
        if mw.col is None or _assessment_active:
            return True, None
        try:
            attempt = HistoryStore(mw.pm.profileFolder()).attempt(int(message[len(RETRY_PREFIX):]))
            if attempt is None:
                raise ValueError('Attempt not found.')
        except (OSError, sqlite3.Error, ValueError):
            showInfo('Assessment Mode could not read the original attempt.', parent=mw)
            return True, None
        if attempt.deck_id not in {deck.id for deck in mw.col.decks.all_names_and_ids()}:
            showInfo('The deck for this assessment no longer exists.', parent=mw)
            return True, None
        start(initial_deck_id=attempt.deck_id, initial_mode=attempt.mode, retry_rules=attempt.retry_rules())
    else:
        return handled
    return True, None


def register():
    menu = mw.form.menuTools.addMenu('Assessment Mode')
    for label, callback in (
        ('Start assessment…', start),
        ('Assessment history…', show_history),
        ('Excluded questions…', show_exclusions),
        (None, None),
        ('Manage presets…', show_presets),
        ('Settings…', show_settings),
    ):
        if label is None:
            menu.addSeparator()
            continue
        action = menu.addAction(label)
        action.triggered.connect(lambda _checked=False, callback=callback: callback())
    gui_hooks.browser_will_show_context_menu.append(browser_exclusion_actions)
    gui_hooks.overview_will_render_content.append(add_overview_assessment_button)
    gui_hooks.webview_did_receive_js_message.append(overview_assessment_message)
    gui_hooks.overview_will_render_bottom.append(add_overview_fallback)
    gui_hooks.deck_browser_will_render_content.append(add_recent_assessments)
    gui_hooks.webview_did_receive_js_message.append(recent_assessment_message)
