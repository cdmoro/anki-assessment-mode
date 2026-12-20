"""Shared Qt rule controls for setup, presets and global defaults."""

from aqt.qt import QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpinBox, Qt, QVBoxLayout, QWidget

from .engine import required_correct
from .settings import DEFAULT_RULES


OPEN_MODES = {'auto': 'Automatic (recall / type)', 'type': 'Type answer',
              'free': 'Free recall', 'generated': 'Generated multiple choice'}
HINT_MODES = {'practice': 'Practice only', 'always': 'Practice and exam', 'never': 'Disabled'}

QUESTION_ORDERS = {
    'random': 'Random',
    'most_lapses': 'Most often forgotten (Most lapses)',
    'shortest_interval': 'Shorter review gaps (Increasing intervals)',
    'oldest_added': 'Oldest added first',
    'latest_added': 'Latest added first',
    'card_position': 'Card position',
    'custom_field': 'Custom field',
}


DIRECTIONAL_ORDERS = ('card_position', 'custom_field')


def describe_order(values, labels=QUESTION_ORDERS):
    order = values.get('question_order')
    label = labels.get(order, '—')
    if order == 'custom_field':
        label += f' ({values.get("order_field") or "No field selected"})'
    if order in DIRECTIONAL_ORDERS:
        label += ' · Descending' if values.get('order_direction') == 'desc' else ' · Ascending'
    return label


class OrderField(QComboBox):
    def __init__(self):
        super().__init__()
        self.setAccessibleName('Order field')
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(9)
        self.available = []
        self.set_fields([])

    def set_fields(self, fields):
        selected = self.currentData() or ''
        self.available = list(fields)
        self.set_field(selected)

    def set_field(self, name):
        self.blockSignals(True)
        self.clear()
        self.addItem('Select field', '')
        for field in self.available:
            self.addItem(field, field)
        if name and name not in self.available:
            self.addItem(f'{name} (unavailable)', name)
        self.setCurrentIndex(max(0, self.findData(name)))
        self.blockSignals(False)
        self.currentIndexChanged.emit(self.currentIndex())

    def valid(self):
        return self.currentData() in self.available


class OrderDirection(QWidget):
    def __init__(self):
        super().__init__()
        self.setAccessibleName('Order direction')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for direction, label, tooltip in (('asc', 'Asc', 'Ascending'), ('desc', 'Desc', 'Descending')):
            button = QPushButton(label)
            button.setObjectName('modeSegment')
            button.setProperty('segment', 'first' if direction == 'asc' else 'last')
            button.setAccessibleName(tooltip)
            button.setToolTip(tooltip)
            button.setCheckable(True)
            button.setAutoDefault(False)
            self.group.addButton(button)
            layout.addWidget(button)
            self.buttons[direction] = button
        self.setValue('asc')

    def value(self):
        return 'desc' if self.buttons['desc'].isChecked() else 'asc'

    def setValue(self, direction):
        self.buttons.get(direction, self.buttons['asc']).setChecked(True)


def apply_rules(rules, values):
    if 'question_order' not in values and values.get('random_order') is False:
        values = {**values, 'question_order': 'oldest_added'}
    for key, widget in rules.items():
        default = DEFAULT_RULES[key]
        value = values.get(key, default)
        if type(value) is not type(default):
            value = default
        if isinstance(widget, QCheckBox):
            widget.setChecked(value)
        elif isinstance(widget, OrderField):
            widget.set_field(value)
        elif isinstance(widget, QComboBox):
            index = widget.findData(value)
            widget.setCurrentIndex(index if index >= 0 else widget.findData(default))
        else:
            widget.setValue(value)


def read_rules(rules):
    values = {}
    for key, widget in rules.items():
        if isinstance(widget, QCheckBox):
            values[key] = widget.isChecked()
        elif isinstance(widget, QComboBox):
            values[key] = widget.currentData()
        else:
            values[key] = widget.value()
    return values


def add_rule_controls(form, layout, *, fields=()):
    count = QSpinBox()
    count.setAccessibleName('Questions')
    count.setRange(1, 100000)
    count.setValue(DEFAULT_RULES['count'])
    form.addRow('Questions', count)

    mark = QSpinBox()
    mark.setAccessibleName('Pass mark')
    mark.setRange(0, 100)
    mark.setValue(DEFAULT_RULES['mark'])
    mark_unit = QComboBox()
    mark_unit.setAccessibleName('Pass mark unit')
    mark_unit.addItem('%', 'percent')
    mark_unit.addItem('correct answers', 'answers')
    mark_row = QHBoxLayout()
    mark_row.addWidget(mark)
    mark_row.addWidget(mark_unit)
    mark_hint = QLabel()
    mark_hint.setObjectName('subtle')
    mark_row.addWidget(mark_hint, 1)
    form.addRow('Pass mark', mark_row)

    def update_mark(*_):
        total = count.value()
        is_percentage = mark_unit.currentData() == 'percent'
        mark.setMaximum(100 if is_percentage else total)
        if is_percentage:
            required = required_correct(total, mark.value())
            mark_hint.setText(f'{required} of {total} correct')
        else:
            mark_hint.setText(f'{100 * mark.value() / total:.1f}%')

    def change_mark_unit():
        total = count.value()
        value = mark.value()
        if mark_unit.currentData() == 'answers':
            converted = required_correct(total, value)
        else:
            converted = 100 * value // total
        mark.blockSignals(True)
        mark.setMaximum(total if mark_unit.currentData() == 'answers' else 100)
        mark.setValue(converted)
        mark.blockSignals(False)
        update_mark()

    count.valueChanged.connect(update_mark)
    mark.valueChanged.connect(update_mark)
    mark_unit.currentIndexChanged.connect(change_mark_unit)
    update_mark()

    minutes = QSpinBox()
    minutes.setAccessibleName('Time limit')
    minutes.setRange(0, 1440)
    minutes.setValue(DEFAULT_RULES['minutes'])
    time_row = QHBoxLayout()
    time_row.addWidget(minutes)
    time_row.addWidget(QLabel('minutes (0 = unlimited)'))
    time_row.addStretch()
    form.addRow('Time limit', time_row)
    question_order = QComboBox()
    question_order.setAccessibleName('Question order')
    question_order.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    question_order.setMinimumContentsLength(12)
    for order, label in QUESTION_ORDERS.items():
        question_order.addItem(label, order)
    question_order.setItemData(
        question_order.findData('most_lapses'),
        'Cards you have forgotten the most times during Anki reviews.',
        Qt.ItemDataRole.ToolTipRole,
    )
    question_order.setItemData(
        question_order.findData('shortest_interval'),
        'Cards with the shortest time between reviews first. Cards without a review interval go last.',
        Qt.ItemDataRole.ToolTipRole,
    )
    question_order.setCurrentIndex(question_order.findData(DEFAULT_RULES['question_order']))
    question_order.setToolTip('Applies to the selected deck and its subdecks before taking the requested number of questions.')
    order_field = OrderField()
    order_field.set_fields(fields)
    direction = OrderDirection()
    order_row = QHBoxLayout()
    order_row.addWidget(question_order, 2)
    order_row.addWidget(order_field, 2)
    order_row.addWidget(direction)
    form.addRow('Question order', order_row)

    def update_order(*_):
        order = question_order.currentData()
        order_field.setVisible(order == 'custom_field')
        direction.setVisible(order in DIRECTIONAL_ORDERS)
        question_order.setToolTip(QUESTION_ORDERS[order] + '\nApplies before taking the requested number of questions.')
        order_field.setToolTip(order_field.currentText() + '\nQuestions without a value go last.')

    question_order.currentIndexChanged.connect(update_order)
    order_field.currentIndexChanged.connect(update_order)
    update_order()
    open_mode = QComboBox()
    open_mode.setAccessibleName('Open questions')
    for value, label in OPEN_MODES.items():
        open_mode.addItem(label, value)
    open_mode.setToolTip('Automatic uses mental recall in practice and typed answers in exams. Generated choices use related answers in the deck, but may be ambiguous or incorrect. They fall back to Automatic if there are too few.')
    generated_warning = QLabel(
        'Experimental: works best with decks containing similar questions and answers. Generated options may be unrelated, ambiguous or also correct. '
        'Questions without enough suitable options remain open.'
    )
    generated_warning.setObjectName('subtle')
    generated_warning.setWordWrap(True)
    generated_warning.setSizePolicy(open_mode.sizePolicy().horizontalPolicy(),
                                    generated_warning.sizePolicy().verticalPolicy())
    open_layout = QVBoxLayout()
    open_layout.setSpacing(4)
    open_layout.addWidget(open_mode)
    open_layout.addWidget(generated_warning)
    form.addRow('Open questions', open_layout)
    def update_generated_warning(*_):
        generated_warning.setVisible(open_mode.currentData() == 'generated')
    open_mode.currentIndexChanged.connect(update_generated_warning)
    update_generated_warning()
    hints = QComboBox()
    hints.setAccessibleName('Hints')
    for value, label in HINT_MODES.items():
        hints.addItem(label, value)
    hints.setToolTip('Progressive hints are recorded separately without changing the score.')
    form.addRow('Hints', hints)
    shuffle_options = QCheckBox('Shuffle answer options')
    shuffle_options.setChecked(DEFAULT_RULES['shuffle_options'])
    layout.addWidget(shuffle_options)
    recall = QCheckBox('Recall only')
    recall.setChecked(DEFAULT_RULES['recall'])
    recall_layout = QVBoxLayout()
    recall_layout.setSpacing(2)
    recall_layout.addWidget(recall)
    recall_hint = QLabel('Hide answer options and recall the answer yourself.')
    recall_hint.setObjectName('subtle')
    recall_hint.setWordWrap(True)
    recall_hint.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    recall_hint.setIndent(recall.style().pixelMetric(recall.style().PixelMetric.PM_IndicatorWidth) + 6)
    recall_layout.addWidget(recall_hint)
    recall_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
    layout.addLayout(recall_layout)
    recall.toggled.connect(lambda checked: shuffle_options.setEnabled(not checked))
    open_mode.setToolTip(open_mode.toolTip() + ' Recall only takes precedence over generated choices.')
    require_all = QCheckBox('Require all answers')
    require_all.setChecked(DEFAULT_RULES['require_all'])
    require_all.setToolTip('Prevent manual submission until every question has been answered.')
    layout.addWidget(require_all)
    rules = {
        'count': count, 'mark_unit': mark_unit, 'mark': mark, 'minutes': minutes, 'question_order': question_order,
        'order_field': order_field, 'order_direction': direction,
        'shuffle_options': shuffle_options, 'recall': recall, 'require_all': require_all,
        'open_mode': open_mode, 'hints': hints,
    }
    return rules
