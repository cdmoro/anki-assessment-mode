"""Opt-in operations on the originating Anki card, outside the exam snapshot."""

from anki.errors import NotFoundError
from aqt import colors
from aqt import gui_hooks
from aqt.flags import FlagManager
from aqt.qt import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QPlainTextEdit,
    QScrollArea, Qt, QVBoxLayout, QWidget,
)
from aqt.theme import ColoredIcon, theme_manager
from aqt.utils import showInfo


def get_card(collection, card_id):
    if collection is None:
        return None
    try:
        return collection.get_card(card_id)
    except NotFoundError:
        return None


def flags_for(main_window):
    # Use Anki's labels and colors, including user-customized flag names.
    manager = getattr(main_window, 'flags', None) or FlagManager(main_window)
    return manager.all()


def flag_icon(flag=None):
    icon = flag.icon if flag is not None else ColoredIcon('icons:flag-variant-outline.svg', colors.FG_DISABLED)
    return theme_manager.icon_from_resources(icon)


class NoteEditorDialog(QDialog):
    """Small native field editor; no webview, Browser or asynchronous save callback."""

    def __init__(self, parent, collection, note):
        super().__init__(parent)
        self.collection = collection
        self.note_id = note.id
        self.original_fields = dict(note.items())
        self.changes = None
        self.fields = {}
        self.initial_text = {}
        self.setWindowTitle('Edit note')
        self.resize(600, 520)
        self.setMinimumSize(360, 320)

        layout = QVBoxLayout(self)
        hint = QLabel('Edit the original note. Fields are shown as stored (including HTML or media tags). '
                      'An assessment already in progress keeps its original questions.')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        form = QFormLayout(body)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        for name, value in self.original_fields.items():
            label = QLabel(name)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            field = QPlainTextEdit()
            field.setAccessibleName(name)
            field.setPlainText(value)
            field.setTabChangesFocus(True)
            field.setFixedHeight(100 if len(value) > 120 or '\n' in value else 64)
            label.setBuddy(field)
            form.addRow(label, field)
            self.fields[name] = field
            # Qt may normalize line endings; never rewrite untouched fields.
            self.initial_text[name] = field.toPlainText()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self.fields:
            next(iter(self.fields.values())).setFocus()

    def save(self):
        edited = {name: field.toPlainText() for name, field in self.fields.items()
                  if field.toPlainText() != self.initial_text[name]}
        if not edited:
            self.accept()
            return
        try:
            note = self.collection.get_note(self.note_id)
            current = dict(note.items())
            if any(name not in current or current[name] != self.original_fields[name] for name in edited):
                raise ValueError('The note changed since this editor opened. Cancel and reopen it to avoid overwriting changes.')
            for name, value in edited.items():
                note[name] = value
            self.changes = self.collection.update_note(note)
        except Exception as error:
            self.error.setText(f'Could not save the note: {error}')
            self.error.show()
            return
        self.accept()


def edit_note(parent, collection, note_id):
    try:
        note = collection.get_note(note_id)
    except NotFoundError:
        showInfo('This note no longer exists.', parent=parent)
        return False
    dialog = NoteEditorDialog(parent, collection, note)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    changes = dialog.changes
    dialog.deleteLater()
    if accepted and changes is not None:
        gui_hooks.operation_did_execute(changes, parent)
    return accepted
