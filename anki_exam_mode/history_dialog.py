"""History browser and a native, dependency-free Qt score chart."""

import sqlite3

from aqt.qt import (
    QColor, QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QPainter, QPen, QPointF, QPushButton, QRectF, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QSizePolicy, Qt, QVBoxLayout, QWidget,
)
from aqt.utils import showInfo

from .exam_widgets import is_dark, style_dialog
from .history import history_deck_scopes
from .rule_controls import describe_order


from .recent_assessments import MODE_LABELS, RECENT_LIMIT, RESULT_COLORS, MUTED_COLORS, attempt_card
MODE_FILTER_LABELS = {None: 'All modes', **MODE_LABELS}
ORDER_LABELS = {
    'random': 'Random', 'most_lapses': 'Most lapses',
    'shortest_interval': 'Shortest interval',
    'oldest_added': 'Oldest added first', 'latest_added': 'Latest added first',
    'card_position': 'Card position', 'custom_field': 'Custom field',
}


def duration_text(seconds):
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return (f'{hours}h ' if hours else '') + f'{minutes}m {seconds:02d}s'


def chart_colors(widget):
    dark = is_dark(widget)
    return {
        'exam': '#86afff' if dark else '#255bc7',
        'practice': '#ffb270' if dark else '#a34d05',
        'muted': MUTED_COLORS[dark],
        'grid': '#454b54' if dark else '#d5dce6',
    }


def result_color(widget, passed):
    return RESULT_COLORS[passed][is_dark(widget)]


class DeckNameLabel(QLabel):
    """Keep the end of a long deck path visible in a narrow card."""
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(name)

    def resizeEvent(self, event):
        parts = self.name.split('::')
        metrics = self.fontMetrics()
        # Prefer complete path segments rather than displaying a partly cut-off
        # parent name. The full original path is available in the card tooltip.
        for start in range(len(parts)):
            suffix = ' › '.join(parts[start:])
            if metrics.horizontalAdvance(suffix) <= self.width():
                self.setText(suffix)
                break
        else:
            self.setText(metrics.elidedText(parts[-1], Qt.TextElideMode.ElideMiddle, self.width()))
        super().resizeEvent(event)


class RecentAttemptCard(QPushButton):
    def __init__(self, parent, attempt, deck_name):
        super().__init__(parent)
        self.attempt = attempt
        self.setObjectName('answerCard')
        self.setAutoDefault(False)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(100)
        card = attempt_card(attempt, deck_name)
        self.setToolTip(card.description)
        self.setAccessibleName(card.description.replace('\n', ', '))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(2)
        name = DeckNameLabel(card.name)
        name.setStyleSheet('font-weight: 600;')
        mode = QLabel(card.mode)
        mode.setObjectName('subtle')
        score = QLabel(card.score)
        score.setStyleSheet('font-size: 22px; font-weight: 700;')
        result = QLabel(card.result)
        result.setStyleSheet(f'color: {result_color(parent, attempt.passed)}; font-size: 12px; font-weight: 600;')
        date = QLabel(card.date)
        date.setStyleSheet(f'color: {chart_colors(parent)["muted"]}; font-size: 11px;')
        for label in (name, mode, score, result, date):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(label)
        self.setFixedHeight(layout.sizeHint().height())


class ScoreChart(QWidget):
    def __init__(self):
        super().__init__()
        self.attempts = []
        self.setMinimumHeight(180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName('Score evolution')

    def set_attempts(self, attempts):
        self.attempts = attempts
        self.setAccessibleName('Score evolution: ' + (
            f'{len(attempts)} attempts, latest score {attempts[-1].score:.1f}%'
            if attempts else 'no attempts'
        ))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = chart_colors(self)
        if not self.attempts:
            painter.setPen(QColor(colors['muted']))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'No completed attempts yet.')
            return
        # Equally spaced attempts in chronological order, with local date labels.
        plot = QRectF(self.rect()).adjusted(48, 12, -16, -30)
        if plot.width() <= 0 or plot.height() <= 0:
            return
        attempts = self.attempts
        count = len(attempts)

        def point(index, percentage):
            x = plot.center().x() if count == 1 else plot.left() + plot.width() * index / (count - 1)
            return QPointF(x, plot.bottom() - plot.height() * percentage / 100)

        for percent in range(0, 101, 25):
            y = point(0, percent).y()
            painter.setPen(QPen(QColor(colors['grid']), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(colors['muted']))
            painter.drawText(QRectF(0, y - 9, 42, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f'{percent}%')

        painter.setPen(QPen(QColor(colors['muted']), 1, Qt.PenStyle.DashLine))
        for index in range(1, count):
            painter.drawLine(point(index - 1, attempts[index - 1].pass_percentage), point(index, attempts[index].pass_percentage))
        if count == 1:
            y = point(0, attempts[0].pass_percentage).y()
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        last_points = {}
        for index, attempt in enumerate(attempts):
            current = point(index, attempt.score)
            color = QColor(colors[attempt.mode])
            painter.setPen(QPen(color, 2))
            if attempt.mode in last_points:
                painter.drawLine(last_points[attempt.mode], current)
            last_points[attempt.mode] = current
            painter.setBrush(color)
            painter.drawEllipse(current, 3, 3)

        painter.setPen(QColor(colors['muted']))
        # Avoid crowded labels. Dates are local, and spacing represents attempts.
        indices = [0] if count == 1 else [0, count - 1]
        if count >= 3 and plot.width() >= 340:
            indices.insert(1, count // 2)
        same_day = attempts[0].local_date.date() == attempts[-1].local_date.date()
        for index in indices:
            date = attempts[index].local_date
            text = date.strftime('%H:%M' if same_day and count > 1 else '%d %b %Y')
            align = Qt.AlignmentFlag.AlignHCenter
            x = point(index, 0).x()
            if count > 1 and index == 0:
                rect = QRectF(plot.left(), plot.bottom() + 7, 120, 18)
                align = Qt.AlignmentFlag.AlignLeft
            elif count > 1 and index == count - 1:
                rect = QRectF(plot.right() - 120, plot.bottom() + 7, 120, 18)
                align = Qt.AlignmentFlag.AlignRight
            else:
                rect = QRectF(x - 60, plot.bottom() + 7, 120, 18)
            painter.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter, text)


class HistoryDialog(QDialog):
    def __init__(self, parent, store, deck_names, accent, *, deck_id=None, mode=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle('Assessment history')
        self.setMinimumSize(620, 500)
        self.resize(850, 800)
        style_dialog(self, accent, native_background=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        historical = store.decks()
        self.mode_counts = store.deck_mode_counts()
        counts = {key: sum(modes.values()) for key, modes in self.mode_counts.items()}
        current = {deck.id: deck.name for deck in deck_names}
        self.current_deck_ids = set(current)
        self.requested_assessment = None
        self.scopes = history_deck_scopes(current, historical, counts)
        recent = store.recent_attempts(RECENT_LIMIT)
        self.recent_cards = []
        if recent:
            layout.addWidget(QLabel('Recent assessments'))
            strip = QHBoxLayout()
            strip.setSpacing(8)
            for attempt in recent:
                card = RecentAttemptCard(self, attempt, self.scopes[attempt.deck_id].name)
                card.clicked.connect(lambda checked=False, attempt=attempt: self.select_attempt(attempt))
                strip.addWidget(card, 1)
                self.recent_cards.append(card)
            if len(recent) < RECENT_LIMIT:
                strip.addStretch(RECENT_LIMIT - len(recent))
            layout.addLayout(strip)

        filters = QFormLayout()
        filters.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        filters.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.deck = QComboBox()
        self.deck.setAccessibleName('History deck')
        self.deck.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.deck.setMinimumContentsLength(20)
        self.deck.setToolTip('Selecting a parent deck includes the completed assessments of its subdecks.')
        for key, scope in sorted(self.scopes.items(), key=lambda item: item[1].name.casefold()):
            label = f'{scope.name} ({scope.count})'
            self.deck.addItem(label, key)
            self.deck.setItemData(self.deck.count() - 1, label, Qt.ItemDataRole.ToolTipRole)
        preferred = deck_id if deck_id in self.scopes else (recent[0].deck_id if recent else None)
        if preferred is not None:
            self.deck.setCurrentIndex(self.deck.findData(preferred))
        else:
            self.deck.setPlaceholderText('No decks with completed assessments')
            self.deck.setEnabled(False)
        filters.addRow('Deck', self.deck)

        self.mode = QComboBox()
        self.mode.setAccessibleName('History mode')
        for value, label in MODE_FILTER_LABELS.items():
            self.mode.addItem(label, value)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        filters.addRow('Mode', self.mode)
        layout.addLayout(filters)

        metrics = QHBoxLayout()
        metrics.setSpacing(16)
        self.metrics = {}
        for key, label in [('best', 'Best score'), ('average', 'Average score'), ('count', 'Attempts')]:
            metric = QVBoxLayout()
            caption = QLabel(label)
            caption.setObjectName('subtle')
            value = QLabel('—')
            value.setObjectName('metricValue')
            value.setAccessibleName(label)
            metric.addWidget(caption)
            metric.addWidget(value)
            metrics.addLayout(metric, 1)
            self.metrics[key] = value
        layout.addLayout(metrics)

        chart_header = QHBoxLayout()
        chart_header.addWidget(QLabel('Score evolution'))
        chart_header.addStretch()
        self.legend = {}
        for key, label in [('exam', '● Exam'), ('practice', '● Practice'), ('muted', '┄ Pass mark')]:
            item = QLabel(label)
            item.setStyleSheet(f'color: {chart_colors(self)[key]};')
            self.legend[key] = item
            chart_header.addWidget(item)
        layout.addLayout(chart_header)
        self.chart = ScoreChart()
        layout.addWidget(self.chart, 2)
        hint = QLabel('Attempts in chronological order')
        hint.setObjectName('subtle')
        layout.addWidget(hint)

        self.table = QTableWidget(0, 8)
        self.table.setAccessibleName('Completed assessment attempts')
        self.table.setHorizontalHeaderLabels(['Date', 'Deck', 'Mode', 'Correct', 'Score', 'Pass mark', 'Time', 'Result'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(75)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 150)
        layout.addWidget(self.table, 3)

        self.details = QLabel('Select an attempt to see its settings.')
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setWordWrap(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.details.setObjectName('subtle')
        layout.addWidget(self.details)
        actions = QHBoxLayout()
        actions.addStretch()
        close = QPushButton('Close')
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        self.start_button = QPushButton('Start assessment…')
        self.start_button.setObjectName('primary')
        self.start_button.setAutoDefault(False)
        self.start_button.clicked.connect(self.request_start)
        actions.addWidget(self.start_button)
        layout.addLayout(actions)

        self.rows = []
        self.deck.currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.show_details)
        self.refresh()

    def refresh(self):
        deck_id = self.deck.currentData()
        can_start = deck_id in self.current_deck_ids
        self.start_button.setEnabled(can_start)
        self.start_button.setToolTip('Start an assessment using the selected deck.' if can_start else
                                     'Select a currently available deck to start an assessment.')
        scope = self.scopes.get(deck_id)
        self.update_mode_counts(scope)
        self.table.setColumnHidden(1, scope is None or scope.deck_ids == {deck_id})
        try:
            attempts = self.store.attempts_for_decks(scope.deck_ids, self.mode.currentData()) if scope else []
        except (sqlite3.Error, OSError, ValueError):
            showInfo('Assessment Mode could not read the history for this profile.', parent=self)
            attempts = []
        scores = [attempt.score for attempt in attempts]
        self.metrics['best'].setText(f'{max(scores):.1f}%' if scores else '—')
        self.metrics['average'].setText(f'{sum(scores) / len(scores):.1f}%' if scores else '—')
        self.metrics['count'].setText(str(len(attempts)))
        self.chart.set_attempts(attempts)
        active_mode = self.mode.currentData()
        for key in MODE_LABELS:
            self.legend[key].setVisible(active_mode in (None, key))
        self.rows = list(reversed(attempts))
        self.table.clearSelection()
        self.table.setRowCount(len(self.rows))
        for row, attempt in enumerate(self.rows):
            full_name = self.scopes[attempt.deck_id].name
            prefix = scope.name + '::'
            # In an aggregated view, show the relative path to distinguish
            # equally named subdecks without repeating the selected parent.
            if full_name.casefold().startswith(prefix.casefold()):
                relative_name = ' › '.join(full_name.split('::')[len(scope.name.split('::')):])
            else:
                relative_name = full_name.split('::')[-1]
            values = (
                attempt.local_date.strftime('%d %b %Y, %H:%M'),
                relative_name,
                MODE_LABELS[attempt.mode], f'{attempt.correct}/{attempt.total}',
                f'{attempt.score:.1f}%', attempt.pass_label,
                duration_text(attempt.elapsed), 'Passed' if attempt.passed else 'Not passed',
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 1:
                    item.setToolTip(full_name)
                if col >= 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col == 7:
                    item.setForeground(QColor(result_color(self, attempt.passed)))
                self.table.setItem(row, col, item)
        if self.rows:
            self.table.selectRow(0)
        self.show_details()

    def update_mode_counts(self, scope):
        members = scope.deck_ids if scope else ()
        counts = {mode: sum(self.mode_counts[key].get(mode, 0) for key in members) for mode in MODE_LABELS}
        counts[None] = sum(counts.values())
        previous = self.mode.blockSignals(True)
        try:
            for mode, label in MODE_FILTER_LABELS.items():
                self.mode.setItemText(self.mode.findData(mode), f'{label} ({counts[mode]})')
        finally:
            self.mode.blockSignals(previous)

    def request_start(self):
        deck_id = self.deck.currentData()
        if deck_id in self.current_deck_ids:
            self.requested_assessment = (deck_id, self.mode.currentData())
            self.accept()

    def select_attempt(self, attempt):
        # Update both filters together, then select the exact attempt, even if
        # several attempts belong to the same deck and mode.
        for combo, value in ((self.deck, attempt.deck_id), (self.mode, attempt.mode)):
            previous = combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(previous)
        self.refresh()
        for row, candidate in enumerate(self.rows):
            if candidate.id == attempt.id:
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, 0))
                break
        self.show_details()

    def show_details(self):
        row = self.table.currentRow()
        attempt = self.rows[row] if 0 <= row < len(self.rows) and self.table.selectedItems() else None
        for card in self.recent_cards:
            card.setChecked(attempt is not None and card.attempt.id == attempt.id)
        if attempt is None:
            self.details.setText('No completed attempts for this selection.' if not self.rows else 'Select an attempt to see its settings.')
            return
        rules = attempt.rules
        limit = rules.get('minutes', 0)
        settings = [
            f'{attempt.correct} correct · {attempt.incorrect} incorrect · {attempt.unanswered} unanswered',
            f'Order: {describe_order(rules, ORDER_LABELS)}',
            f'Time limit: {limit} min' if limit else 'No time limit',
            f'Recall: {"On" if rules.get("recall") else "Off"}',
            f'Shuffle options: {"On" if rules.get("shuffle_options") else "Off"}',
            f'Require all: {"On" if rules.get("require_all") else "Off"}',
        ]
        usage = rules.get('hint_usage')
        if usage is not None:
            settings.append(f'Hints: {usage["hints_used"]} across {usage["hinted_questions"]} questions · {usage["correct_with_hints"]} correct with hints · {attempt.correct - usage["correct_with_hints"]} correct without hints')
        self.details.setText(' · '.join(settings))
