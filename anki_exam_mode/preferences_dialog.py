"""Profile preferences and an independent native preset manager."""

from pathlib import Path
import sqlite3

from aqt import mw
from aqt.qt import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QTabWidget, Qt, QVBoxLayout, QWidget,
)
from aqt.utils import showInfo

from .data_export import write_export
from .exam_widgets import style_dialog
from .rule_controls import add_rule_controls, apply_rules, describe_order, read_rules, OPEN_MODES, HINT_MODES
from .question_bank import field_names
from .settings import ACCENTS, normalize_rules


def muted(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName('subtle')
    return label


class PresetEditor(QDialog):
    def __init__(self, parent, settings, name=None):
        super().__init__(parent)
        self.settings = settings
        self.original_name = name
        self.setWindowTitle('Edit preset' if name is not None else 'New preset')
        self.resize(600, 420)
        style_dialog(self, settings.accent, native_background=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        self.name = QLineEdit(name or '')
        self.name.setAccessibleName('Preset name')
        self.name.setReadOnly(name is not None)
        form.addRow('Name', self.name)
        self.rules = add_rule_controls(form, layout, fields=field_names(mw.col) if mw and mw.col else ())
        apply_rules(self.rules, settings.presets[name] if name is not None else settings.default_rules)
        layout.addWidget(muted('Presets can be used in either Practice or Exam.'))
        layout.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if name is None:
            self.name.setFocus()

    def save(self):
        try:
            name = self.settings.validate_preset_name(self.name.text())
            if self.original_name is None and name in self.settings.presets:
                raise ValueError('A preset with this name already exists.')
            if self.rules['question_order'].currentData() == 'custom_field' and not self.rules['order_field'].currentData():
                raise ValueError('Choose a custom order field.')
            self.settings.put_preset(name, read_rules(self.rules))
        except ValueError as error:
            showInfo(str(error), parent=self)
            return
        except OSError:
            showInfo('Could not save the preset.', parent=self)
            return
        self.saved_name = name
        self.accept()


class PresetManager(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle('Manage presets')
        self.resize(730, 440)
        self.setMinimumSize(560, 360)
        style_dialog(self, settings.accent, native_background=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        heading = QLabel('Manage presets')
        heading.setObjectName('heading')
        layout.addWidget(heading)
        split = QHBoxLayout()
        self.list = QListWidget()
        self.list.setAccessibleName('Saved presets')
        split.addWidget(self.list, 2)
        details = QWidget()
        detail_layout = QVBoxLayout(details)
        detail_layout.setContentsMargins(10, 0, 0, 0)
        self.detail_title = QLabel()
        self.detail_title.setObjectName('heading')
        self.detail_title.setWordWrap(True)
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        detail_layout.addWidget(self.detail_title)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        detail_layout.addWidget(self.detail, 1)
        split.addWidget(details, 3)
        layout.addLayout(split, 1)

        actions = QHBoxLayout()
        for label, callback in (
            ('New…', self.new), ('Edit…', self.edit),
            ('Rename…', self.rename), ('Duplicate…', self.duplicate), ('Delete', self.delete),
        ):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            actions.addWidget(button)
            if label == 'New…':
                self.new_button = button
            else:
                setattr(self, label.rstrip('…').lower() + '_button', button)
        actions.addStretch()
        layout.addLayout(actions)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self.list.currentItemChanged.connect(self.update_details)
        self.list.itemDoubleClicked.connect(lambda _: self.edit())
        self.refresh()

    def selected_name(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def refresh(self, selected=None):
        selected = selected if selected is not None else self.selected_name()
        self.list.blockSignals(True)
        self.list.clear()
        for name in sorted(self.settings.presets, key=str.casefold):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(item)
            if name == selected:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self.update_details()

    def update_details(self, *_):
        name = self.selected_name()
        for button in (self.edit_button, self.rename_button, self.duplicate_button, self.delete_button):
            button.setEnabled(name is not None)
        if name is None:
            self.detail_title.setText('No presets')
            self.detail.setText('Create a preset to reuse your exam rules.')
            return
        rules = normalize_rules(self.settings.presets[name])
        self.detail_title.setText(name)
        mark = f'{rules["mark"]}%' if rules['mark_unit'] == 'percent' else f'{rules["mark"]} correct answers'
        minutes = f'{rules["minutes"]} minutes' if rules['minutes'] else 'Unlimited'
        self.detail.setText('\n'.join((
            f'Questions: {rules["count"]}',
            f'Pass mark: {mark}',
            f'Time limit: {minutes}',
            f'Question order: {describe_order(rules)}',
            f'Shuffle answer options: {"Yes" if rules["shuffle_options"] else "No"}',
            f'Recall only: {"Yes" if rules["recall"] else "No"}',
            f'Open questions: {OPEN_MODES[rules["open_mode"]]}',
            f'Hints: {HINT_MODES[rules["hints"]]}',
            f'Require all answers: {"Yes" if rules["require_all"] else "No"}',
        )))

    def open_editor(self, name=None):
        editor = PresetEditor(self, self.settings, name)
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.refresh(editor.saved_name)
        editor.deleteLater()

    def new(self):
        self.open_editor()

    def edit(self):
        name = self.selected_name()
        if name is not None:
            self.open_editor(name)

    def name_prompt(self, title, initial):
        name, accepted = QInputDialog.getText(self, title, 'Preset name', text=initial)
        return name.strip() if accepted else None

    def rename(self):
        old = self.selected_name()
        if old is None:
            return
        name = self.name_prompt('Rename preset', old)
        if name is None:
            return
        try:
            self.settings.rename_preset(old, name)
            self.refresh(name)
        except (OSError, ValueError) as error:
            showInfo(f'Could not rename preset: {error}', parent=self)

    def duplicate(self):
        old = self.selected_name()
        if old is None:
            return
        initial = old + ' copy'
        suffix = 2
        while initial in self.settings.presets:
            initial = f'{old} copy {suffix}'
            suffix += 1
        name = self.name_prompt('Duplicate preset', initial)
        if name is None:
            return
        try:
            name = self.settings.validate_preset_name(name)
            if name in self.settings.presets:
                raise ValueError('A preset with this name already exists.')
            self.settings.put_preset(name, self.settings.presets[old])
            self.refresh(name)
        except (OSError, ValueError) as error:
            showInfo(f'Could not duplicate preset: {error}', parent=self)

    def delete(self):
        name = self.selected_name()
        if name is None:
            return
        if QMessageBox.question(self, 'Delete preset', f'Delete “{name}”?',
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                               QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.settings.delete_preset(name)
            self.refresh()
        except OSError:
            showInfo('Could not delete the preset.', parent=self)

class SettingsDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle('Assessment Mode settings')
        self.resize(640, 520)
        self.setMinimumSize(480, 460)
        style_dialog(self, settings.accent, native_background=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)

        general = QWidget()
        general_layout = QVBoxLayout(general)
        general_layout.setContentsMargins(16, 16, 16, 16)
        general_form = QFormLayout()
        general_layout.addLayout(general_form)
        self.accent = QButtonGroup(self)
        swatches = QHBoxLayout()
        for name, (color, _, _) in ACCENTS.items():
            swatch = QPushButton()
            swatch.setCheckable(True)
            swatch.setAutoDefault(False)
            swatch.setFixedSize(28, 28)
            swatch.setAccessibleName(f'{name} accent')
            swatch.setToolTip(name)
            swatch.setStyleSheet(f'''QPushButton {{ background: {color}; color: white; border: 2px solid transparent;
                border-radius: 14px; font-weight: 700; }} QPushButton:focus {{ border-color: palette(text); }}''')
            swatch.toggled.connect(lambda checked, button=swatch: button.setText('✓' if checked else ''))
            self.accent.addButton(swatch)
            swatch.setChecked(name == settings.accent)
            swatches.addWidget(swatch)
        swatches.addStretch()
        self.accent.buttonClicked.connect(lambda button: style_dialog(self, button.toolTip(), native_background=True))
        general_form.addRow('Accent color', swatches)
        self.remember = QCheckBox('Remember the last settings for each deck')
        self.remember.setChecked(settings.remember_deck_enabled)
        general_layout.addWidget(self.remember)
        general_layout.addWidget(muted('When off, new sessions start with your global defaults. Saved deck settings are kept for when you turn this back on.'))
        self.show_recent = QCheckBox('Show recent assessments on deck list')
        self.show_recent.setChecked(settings.show_recent_assessments)
        general_layout.addWidget(self.show_recent)
        general_layout.addStretch()
        tabs.addTab(general, 'General')

        defaults = QWidget()
        default_layout = QVBoxLayout(defaults)
        default_layout.setContentsMargins(16, 16, 16, 16)
        default_form = QFormLayout()
        default_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        default_layout.addLayout(default_form)
        self.mode = QComboBox()
        self.mode.setAccessibleName('Default mode')
        self.mode.addItem('Practice', 'practice')
        self.mode.addItem('Exam', 'exam')
        self.mode.setCurrentIndex(self.mode.findData(settings.default_mode))
        default_form.addRow('Default mode', self.mode)
        default_layout.addWidget(muted('A remembered deck configuration takes priority over these defaults.'))
        self.rule_panel = QWidget()
        controls_layout = QVBoxLayout(self.rule_panel)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        rules_form = QFormLayout()
        rules_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        controls_layout.addLayout(rules_form)
        self.rules = add_rule_controls(rules_form, controls_layout, fields=field_names(mw.col) if mw and mw.col else ())
        apply_rules(self.rules, settings.default_rules)
        default_layout.addWidget(self.rule_panel)
        default_layout.addStretch()
        tabs.addTab(defaults, 'Defaults')

        shortcuts = QWidget()
        shortcut_layout = QVBoxLayout(shortcuts)
        shortcut_layout.setContentsMargins(16, 16, 16, 16)
        shortcuts_form = QFormLayout()
        from aqt.qt import QKeySequence
        modifier = QKeySequence('Ctrl+E').toString(QKeySequence.SequenceFormat.NativeText).removesuffix('E').strip()
        # Qt uses Ctrl for the platform's Command modifier on macOS.
        key = lambda value: modifier + value
        for label, shortcut in (
            ('Select answer option', '1–9, 0'),
            ('Verify / reveal / next', 'Enter'),
            ('Submit open answer', key('Enter')),
            ('Grade answer (incorrect / correct)', '1 / 2'),
            ('Edit note (Practice only)', f'E / {key("E")}'),
            ('Assign card flag', key('1–7')),
            ('Remove card flag', key('0')),
        ):
            shortcuts_form.addRow(label, QLabel(shortcut))
        shortcut_layout.addLayout(shortcuts_form)
        shortcut_layout.addStretch()
        tabs.addTab(shortcuts, 'Shortcuts')

        data = QWidget()
        data_layout = QVBoxLayout(data)
        data_layout.setContentsMargins(16, 16, 16, 16)
        data_layout.addWidget(muted('Export data from this Anki profile as JSON. Pending sessions and Anki collection data are not included.'))
        for kind, label in (('history', 'Export history…'), ('presets', 'Export presets…'), ('exclusions', 'Export exclusions…')):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, kind=kind: self.export(kind))
            data_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        data_layout.addStretch()
        tabs.addTab(data, 'Data')

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        if self.rules['question_order'].currentData() == 'custom_field' and not self.rules['order_field'].currentData():
            showInfo('Choose a custom order field.', parent=self)
            return
        try:
            self.settings.save(accent=self.accent.checkedButton().toolTip(),
                               remember_deck=self.remember.isChecked(),
                               default_mode=self.mode.currentData(),
                               show_recent_assessments=self.show_recent.isChecked(),
                               default_rules=read_rules(self.rules))
        except OSError:
            showInfo('Could not save Assessment Mode settings.', parent=self)
            return
        self.accept()

    def export(self, kind):
        path, _ = QFileDialog.getSaveFileName(self, f'Export {kind}',
                                            str(Path.home() / f'assessment-mode-{kind}.json'), 'JSON files (*.json)')
        if not path:
            return
        try:
            write_export(self.settings.path.parent, kind, path)
        except (OSError, sqlite3.Error, ValueError):
            showInfo(f'Could not export {kind}.', parent=self)
            return
        showInfo(f'{kind.capitalize()} exported successfully.', parent=self)
