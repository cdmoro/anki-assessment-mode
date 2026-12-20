"""Map a note type using a sample note from the question bank."""

from aqt.qt import (
    QButtonGroup, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QRadioButton, QSizePolicy,
    QScrollArea, QTextDocumentFragment, Qt, QVBoxLayout, QWidget,
)

from .engine import normalize
from .audio import strip_audio
from .exam_widgets import style_dialog
from .mappings import ANSWER_FORMATS, valid_mapping


SEPARATOR_LABELS = {',': 'Comma', ' ': 'Space', ';': 'Semicolon', '\n': 'New line'}


def edit_mapping(parent, note, initial, accent):
    fields = dict(note.items())
    dialog = QDialog(parent)
    dialog.setWindowTitle('Map note type fields')
    style_dialog(dialog, accent)
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(16, 16, 16, 12)
    outer.setSpacing(12)
    scroll = QScrollArea()
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 8, 0)
    layout.setSpacing(9)
    layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    scroll.setWidget(body)
    outer.addWidget(scroll, 1)
    title = QLabel(note.note_type()['name'])
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setObjectName('heading')
    title.setWordWrap(True)
    title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    layout.addWidget(title)
    introduction = QLabel(
        'Check the suggested fields or select them yourself. '
        'Your mapping is saved for future sessions without changing your notes.'
    )
    introduction.setWordWrap(True)
    introduction.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    introduction.setObjectName('subtle')
    layout.addWidget(introduction)
    layout.addWidget(QLabel('What kind of questions does this note type contain?'))
    direct = QRadioButton('Question and answer (Q&&A)')
    multiple_choice = QRadioButton('Multiple choice')
    question_types = QButtonGroup(dialog)
    for button in (direct, multiple_choice):
        question_types.addButton(button)
        layout.addWidget(button)
    if 'options' in initial:
        multiple_choice.setChecked(True)
    elif initial.get('question') and initial.get('answer'):
        direct.setChecked(True)

    mapping_fields = QWidget()
    form = QFormLayout(mapping_fields)
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(16)
    form.setVerticalSpacing(7)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
    layout.addWidget(mapping_fields)

    def field_selector(label, empty_label, selected=None):
        selector = QComboBox()
        selector.setAccessibleName(label)
        selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        selector.setMinimumContentsLength(16)
        selector.addItem(empty_label, '')
        for name in fields:
            selector.addItem(name, name)
        selector.setCurrentIndex(max(0, selector.findData(selected)))
        return selector

    question = field_selector('Question', 'Select a field', initial.get('question'))
    form.addRow('Question', question)
    answer = field_selector('Answer', 'Select a field', initial.get('answer'))
    explanation = field_selector('Explanation', 'None', initial.get('explanation'))
    source = field_selector('Source', 'None', initial.get('source'))
    hint = field_selector('Hint', 'None', initial.get('hint'))

    options = []
    option_actions = QWidget()
    option_buttons = QHBoxLayout(option_actions)
    option_buttons.setContentsMargins(0, 0, 0, 0)
    add = QPushButton('Add option')
    remove = QPushButton('Remove last option')
    for button in (add, remove):
        button.setAutoDefault(False)
        button.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        option_buttons.addWidget(button)
    option_buttons.addStretch()
    form.addRow('', option_actions)
    form.addRow('Answer', answer)

    key_format = QComboBox()
    key_format.setAccessibleName('Answer key format')
    key_format.setToolTip('How the correct answer is stored: letters (A, B), numbers (1, 2), or the option text.')
    for key, label in ANSWER_FORMATS.items():
        key_format.addItem(label, key)
    key_format.setCurrentIndex(max(0, key_format.findData(initial.get('format', 'auto'))))
    form.addRow('Answer format', key_format)
    detected = QLabel()
    detected.setAccessibleName('Detected answer key')
    detected.setObjectName('subtle')
    detected.setTextFormat(Qt.TextFormat.PlainText)
    detected.setWordWrap(True)
    detected.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    form.addRow('', detected)
    separator = QComboBox()
    separator.setAccessibleName('Answer key separator')
    separator.setToolTip('What separates multiple correct answers, for example the comma in A,C. Leave on Auto-detect if unsure.')
    for label, value in [('Auto-detect', None), *((label, mark) for mark, label in SEPARATOR_LABELS.items()),
                         ('Custom separator', '')]:
        separator.addItem(label, value)
    saved_separator = initial.get('separator')
    separator_index = separator.findData(saved_separator)
    separator.setCurrentIndex(separator_index if separator_index >= 0 else separator.findData(''))
    custom_separator = QLineEdit(saved_separator if separator_index < 0 else '')
    custom_separator.setAccessibleName('Custom separator')
    custom_separator.setPlaceholderText('e.g. |')
    separator_row = QHBoxLayout()
    separator_row.addWidget(separator)
    separator_row.addWidget(custom_separator)
    form.addRow('Answer separator', separator_row)
    form.addRow('Explanation (optional)', explanation)
    form.addRow('Source (optional)', source)
    form.addRow('Hint (optional)', hint)

    preview = QLabel()
    preview.setAccessibleName('Sample note preview')
    preview.setTextFormat(Qt.TextFormat.PlainText)
    preview.setWordWrap(True)
    preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(preview)
    layout.addStretch()
    buttons = QHBoxLayout()
    skip = QPushButton('Skip note type')
    save_button = QPushButton('Save mapping')
    skip.setAutoDefault(False)
    skip.clicked.connect(dialog.reject)
    save_button.clicked.connect(dialog.accept)
    buttons.addWidget(skip)
    buttons.addStretch()
    buttons.addWidget(save_button)
    outer.addLayout(buttons)

    def current_mapping():
        mapping = {
            role: selector.currentData()
            for role, selector in (
                ('question', question), ('answer', answer), ('explanation', explanation), ('source', source), ('hint', hint),
            )
            if selector.currentData()
        }
        if multiple_choice.isChecked():
            mapping['options'] = [selector.currentData() for selector in options]
            mapping['format'] = key_format.currentData()
            delimiter = separator.currentData()
            if delimiter == '':
                delimiter = custom_separator.text()
            if delimiter is not None:
                mapping['separator'] = delimiter
        return mapping

    def sample_text(value):
        return QTextDocumentFragment.fromHtml(strip_audio(value)).toPlainText().strip()[:180]

    def refresh():
        selected = question_types.checkedButton() is not None
        has_choices = multiple_choice.isChecked()
        mapping_fields.setVisible(selected)
        preview.setVisible(selected)
        answer_label = 'Correct answer key' if has_choices else 'Answer'
        form.labelForField(answer).setText(answer_label)
        answer.setAccessibleName(answer_label)
        for row in (*options, option_actions, detected, key_format, separator_row):
            form.setRowVisible(row, has_choices)
        custom_separator.setVisible(separator.currentData() == '')
        mapping = current_mapping()
        ready = selected and valid_mapping(mapping, fields)
        if has_choices:
            ready = ready and any(mapping['options'])
        save_button.setEnabled(ready)
        detected.setText('Auto-detect reads letters (A, C), numbers (1, 3), or option text.')
        if not ready:
            preview.setText('Select the fields to preview a sample note.')
        else:
            lines = ['Sample note', f'Question: {sample_text(fields[mapping["question"]])}']
            if has_choices:
                lines.append(f'Key in note: {sample_text(fields[mapping["answer"]])}')
            try:
                sample = normalize(0, fields, mapping)
            except ValueError as error:
                detected.setText('Could not read the sample answer. Check the format and separator.')
                lines.append(str(error))
            else:
                answers = ' • '.join(sample_text(value) or '[media]' for value in sample.answers)
                if has_choices and not sample.options:
                    detected.setText('This sample has no filled options.')
                elif has_choices:
                    format_label = ANSWER_FORMATS[sample.key_format].split(' (')[0]
                    separators = ', '.join(SEPARATOR_LABELS.get(mark, repr(mark)) for mark in sample.key_separators)
                    status = separators or 'No separator needed'
                    detected.setText(f'Detected: {format_label} · {status}' if key_format.currentData() == 'auto' else f'{format_label} · {status}')
                    lines.append(f'Correct options: {answers}')
                else:
                    lines.append(f'Answer: {answers}')
            preview.setText('\n'.join(lines))
        form.invalidate()
        mapping_fields.updateGeometry()
        body.updateGeometry()

    def update_option_rows():
        remove.setEnabled(len(options) > 2)
        add.setEnabled(len(options) < 26)
        refresh()

    def add_option(selected=''):
        position = len(options)
        position_label = f'{chr(ord("A") + position)} / {position + 1}'
        selector = field_selector(f'Option {position_label}', 'Unused slot', selected)
        options.append(selector)
        row, _ = form.getWidgetPosition(option_actions)
        form.insertRow(row, f'Option {position_label}', selector)
        selector.currentIndexChanged.connect(refresh)
        update_option_rows()

    def remove_option():
        form.removeRow(options.pop())
        update_option_rows()

    initial_options = initial.get('options', [])
    for index in range(max(2, len(initial_options))):
        add_option(initial_options[index] if index < len(initial_options) else '')
    add.clicked.connect(lambda: add_option())
    remove.clicked.connect(remove_option)
    for selector in (question, answer, explanation, source, hint, key_format, separator):
        selector.currentIndexChanged.connect(refresh)
    question_types.buttonClicked.connect(refresh)
    custom_separator.textChanged.connect(refresh)
    refresh()
    dialog.ensurePolished()
    dialog.setMinimumSize(460, 360)
    screen = dialog.screen().availableGeometry()
    dialog.resize(min(620, screen.width() - 40), min(740, screen.height() - 80))
    if dialog.exec() == QDialog.DialogCode.Accepted and save_button.isEnabled():
        return current_mapping()
    return None
