"""Manage excluded questions using native Qt controls."""

from datetime import datetime
import sqlite3

from anki.errors import NotFoundError
from aqt.qt import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHeaderView, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QTextDocumentFragment, Qt, QVBoxLayout,
)
from aqt.utils import showInfo

from .card_actions import edit_note
from .audio import strip_audio
from .exam_widgets import style_dialog
from .exclusions import ExclusionStore
from .mappings import MappingStore, known_mapping, suggested_mapping, valid_mapping


def plain(html):
    return ' '.join(QTextDocumentFragment.fromHtml(strip_audio(html)).toPlainText().replace('\ufffc', '[Media]').split()) or '[Media or empty question]'


class ExclusionController:
    def __init__(self, main_window):
        self.main_window = main_window
        self.collection = main_window.col
        self.store = ExclusionStore(main_window.pm.profileFolder())

    def note_id(self, question):
        if question.note_id is not None:
            return question.note_id
        try:
            return self.collection.get_card(question.card_id).nid
        except NotFoundError:
            return None

    def describe(self, note_id, *, prompt=None):
        """Resolve current fields and decks (the snapshot is a deleted-note fallback)."""
        try:
            note = self.collection.get_note(note_id)
        except NotFoundError:
            return None
        fields = dict(note.items())
        if prompt is None:
            try:
                stored = MappingStore(self.main_window.pm.profileFolder()).get(note.mid)
            except (OSError, ValueError):
                stored = None
            mapping = stored if valid_mapping(stored, list(fields)) else known_mapping(list(fields)) or suggested_mapping(list(fields))
            prompt = fields.get((mapping or {}).get('question'), next(iter(fields.values()), ''))
        deck_ids = self.collection.db.list('SELECT DISTINCT did FROM cards WHERE nid=?', note_id)
        decks = {deck.id: deck.name for deck in self.collection.decks.all_names_and_ids()}
        names = sorted(decks[did] for did in deck_ids if did in decks)
        return plain(prompt), ', '.join(names) or 'No deck', deck_ids

    def exclude_notes(self, note_ids, *, question=None):
        records = []
        for nid in set(note_ids):
            description = self.describe(nid, prompt=question.prompt if question is not None else None)
            if description is not None:
                prompt, deck_name, _ = description
                records.append((nid, prompt, deck_name))
        self.store.exclude(records)

    def is_excluded(self, question):
        return self.note_id(question) in self.store.ids()

    def toggle(self, question):
        nid = self.note_id(question)
        if nid is None:
            return False
        if nid in self.store.ids():
            self.store.restore([nid])
        else:
            self.exclude_notes([nid], question=question)
        return True


class ExclusionsDialog(QDialog):
    def __init__(self, parent, controller, accent, *, deck_id=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle('Excluded questions')
        self.resize(800, 540)
        self.setMinimumSize(540, 360)
        style_dialog(self, accent, native_background=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        heading = QLabel('Excluded questions')
        heading.setObjectName('heading')
        layout.addWidget(heading)
        hint = QLabel('Excluded notes stay available in Practice and in Anki. They are omitted from new exams.')
        hint.setWordWrap(True)
        hint.setObjectName('subtle')
        layout.addWidget(hint)
        filters = QHBoxLayout()
        self.deck = QComboBox()
        self.deck.setAccessibleName('Filter by deck')
        self.deck.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.deck.setMinimumContentsLength(18)
        self.deck.addItem('All decks', None)
        self.deck_names = {deck.id: deck.name for deck in controller.collection.decks.all_names_and_ids()}
        for did, name in sorted(self.deck_names.items(), key=lambda item: item[1].casefold()):
            self.deck.addItem(name, did)
        self.deck.setCurrentIndex(max(0, self.deck.findData(deck_id)))
        filters.addWidget(self.deck, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search questions…')
        self.search.setAccessibleName('Search excluded questions')
        filters.addWidget(self.search, 1)
        layout.addLayout(filters)
        self.count = QLabel()
        self.count.setObjectName('subtle')
        layout.addWidget(self.count)
        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName('Excluded questions')
        self.table.setHorizontalHeaderLabels(['Question', 'Deck', 'Excluded on'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)
        actions = QHBoxLayout()
        self.edit = QPushButton('Edit note')
        self.edit.setAutoDefault(False)
        self.edit.clicked.connect(self.edit_note)
        actions.addWidget(self.edit)
        self.restore = QPushButton('Restore selected')
        self.restore.setAutoDefault(False)
        self.restore.clicked.connect(self.restore_selected)
        actions.addWidget(self.restore)
        actions.addStretch()
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.deck.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.reload()

    def reload(self):
        self.rows = []
        for record in self.controller.store.records():
            description = self.controller.describe(record.note_id)
            if description is None:
                prompt, deck, ids = record.prompt, record.deck_name + ' (deleted note)', []
            else:
                prompt, deck, ids = description
            self.rows.append((record, prompt, deck, ids))
        self.refresh()

    def refresh(self, *_):
        deck_id = self.deck.currentData()
        name = self.deck_names.get(deck_id)
        descendants = {did for did, deck in self.deck_names.items()
                       if name is not None and (did == deck_id or deck.startswith(name + '::'))}
        search = self.search.text().strip().casefold()
        rows = [(record, prompt, deck, ids) for record, prompt, deck, ids in self.rows
                if (deck_id is None or descendants.intersection(ids))
                and search in (prompt + ' ' + deck).casefold()]
        self.table.setRowCount(0)
        for record, prompt, deck, ids in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            date = datetime.fromisoformat(record.excluded_at).astimezone().strftime('%d %b %Y, %H:%M')
            for col, value in enumerate((prompt, deck, date)):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                item.setData(Qt.ItemDataRole.UserRole, record.note_id)
                self.table.setItem(row, col, item)
        self.count.setText(f'{len(rows)} excluded question{"s" if len(rows) != 1 else ""}')
        self.update_actions()

    def selected_ids(self):
        return [self.table.item(index.row(), 0).data(Qt.ItemDataRole.UserRole)
                for index in self.table.selectionModel().selectedRows()]

    def update_actions(self):
        ids = self.selected_ids()
        self.restore.setEnabled(bool(ids))
        self.edit.setEnabled(len(ids) == 1 and bool(self.controller.collection.db.list(
            'SELECT id FROM cards WHERE nid=? LIMIT 1', ids[0])))

    def restore_selected(self):
        try:
            self.controller.store.restore(self.selected_ids())
            self.reload()
        except (OSError, sqlite3.Error):
            showInfo('Could not restore the selected questions.', parent=self)

    def edit_note(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        if edit_note(self, self.controller.collection, ids[0]):
            self.reload()
