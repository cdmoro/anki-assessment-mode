"""Exam summary and on-demand review of missed questions."""

from html import escape
import sqlite3

from aqt.utils import showInfo

from aqt.qt import (
    QAbstractItemView, QCheckBox, QColor, QDialog, QFrame, QHeaderView, QHBoxLayout, QKeySequence, QLabel, QPainter, QPen, QProgressBar, QPushButton, QShortcut, QTableWidget, QTableWidgetItem,
    QRectF, QTextBrowser, QTextDocumentFragment, Qt, QVBoxLayout, QWidget,
)

from .audio import AudioLinks, strip_audio, stop_audio
from .exam_widgets import is_dark, style_dialog
from .settings import DEFAULT_ACCENT


TRY_AGAIN = 2


def open_answer_text(answer):
    return escape(answer).replace('\n', '<br>') if answer else 'Answered mentally'


class OpenAnswerReviewDialog(QDialog):
    """Review all submitted open answers in a navigable list before final grading."""

    def __init__(self, parent, session, open_responses, media_url, accent, *, initial_grades=None, on_grades_changed=None):
        super().__init__(parent)
        self.session = session
        self.open_responses = open_responses
        self.indices = sorted(open_responses)
        self.grades = {}
        self.on_grades_changed = on_grades_changed
        self.setWindowTitle('Grade open answers')
        self.resize(880, 680)
        self.setMinimumSize(560, 420)
        style_dialog(self, accent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self.heading = QLabel()
        self.heading.setObjectName('heading')
        layout.addWidget(self.heading)
        if self.on_grades_changed is not None:
            hint = QLabel('You can close this window and finish grading later.')
            hint.setObjectName('subtle')
            hint.setWordWrap(True)
            layout.addWidget(hint)
        self.progress = QProgressBar()
        self.progress.setObjectName('examProgress')
        self.progress.setAccessibleName('Answers graded')
        self.progress.setRange(0, len(self.indices))
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        layout.addWidget(self.progress)

        self.table = QTableWidget(len(self.indices), 5)
        self.table.setAccessibleName('Open answers to grade')
        self.table.setHorizontalHeaderLabels(['#', 'Question', 'Your answer', 'Reference answer', 'Grade'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for column in (0, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setMinimumSectionSize(38)
        layout.addWidget(self.table, 3)

        self.exact_matches = set()
        for row, index in enumerate(self.indices):
            question = session.questions[index]
            answer = open_responses[index]
            references = [QTextDocumentFragment.fromHtml(strip_audio(html)).toPlainText().strip() for html in question.answers]
            prompt = QTextDocumentFragment.fromHtml(strip_audio(question.prompt)).toPlainText().strip()
            if answer and any(answer.strip() == reference and '\ufffc' not in reference for reference in references):
                self.exact_matches.add(index)
            values = (str(index + 1), prompt or '[Media]', answer or 'Answered mentally',
                      ' / '.join(references) or '[Media]', 'Ungraded')
            for column, value in enumerate(values):
                item = QTableWidgetItem(value.replace('\ufffc', '[Media]'))
                item.setToolTip(value.replace('\ufffc', '[Media]'))
                self.table.setItem(row, column, item)

        self.content = QTextBrowser()
        self.content.setObjectName('reviewContent')
        self.content.setOpenLinks(False)
        self.audio = AudioLinks()
        self.content.anchorClicked.connect(lambda url: self.audio.clicked(url))
        self.finished.connect(lambda _: stop_audio())
        self.content.document().setBaseUrl(media_url)
        self.content.document().setDocumentMargin(12)
        layout.addWidget(self.content, 2)

        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.match_button = QPushButton('Mark exact matches correct')
        self.match_button.setAutoDefault(False)
        self.match_button.setToolTip('Mark ungraded typed answers that exactly match a reference answer.')
        self.match_button.clicked.connect(self.mark_exact_matches)
        actions.addWidget(self.match_button)
        actions.addStretch()
        for label, grade, key in [('Incorrect', False, '1'), ('Correct', True, '2')]:
            button = QPushButton(f'{label} ({key})')
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, value=grade: self.grade(value))
            actions.addWidget(button)
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda value=grade: self.grade(value))
        self.finish_button = QPushButton('Finish review')
        self.finish_button.setObjectName('primary')
        self.finish_button.setAutoDefault(False)
        self.finish_button.clicked.connect(self.complete_review)
        actions.addWidget(self.finish_button)
        self.table.currentCellChanged.connect(self.show_current)
        for row, index in enumerate(self.indices):
            if index in (initial_grades or {}):
                self.set_grade(row, initial_grades[index])
        if self.indices:
            self.table.selectRow(0)
            self.select_next_ungraded(-1)
        self.refresh()

    def show_current(self, *_):
        row = self.table.currentRow()
        if not 0 <= row < len(self.indices):
            return
        index = self.indices[row]
        question = self.session.questions[index]
        self.audio = AudioLinks()
        self.content.setHtml(
            f'<p><b>Question {index + 1}</b></p><p>{self.audio.field(question.prompt)}</p>'
            f'<p><b>Your answer:</b> {open_answer_text(self.open_responses[index])}</p>'
            f'<p><b>Reference answer:</b> {" / ".join(self.audio.field(answer) for answer in question.answers)}</p>'
        )

    def refresh(self):
        self.heading.setText(f'Grade open answers · {len(self.grades)} of {len(self.indices)} graded')
        self.progress.setValue(len(self.grades))
        self.finish_button.setEnabled(len(self.grades) == len(self.indices))
        remaining_matches = self.exact_matches - self.grades.keys()
        self.match_button.setText(f'Mark exact matches correct ({len(remaining_matches)})')
        self.match_button.setEnabled(bool(remaining_matches))
        self.show_current()

    def set_grade(self, row, grade):
        index = self.indices[row]
        self.grades[index] = grade
        item = self.table.item(row, 4)
        item.setText('Correct' if grade else 'Incorrect')
        dark = is_dark(self)
        item.setForeground(QColor(('#4ad180' if dark else '#157347') if grade else ('#ff817d' if dark else '#b02932')))

    def select_next_ungraded(self, after):
        for offset in range(1, len(self.indices) + 1):
            row = (after + offset) % len(self.indices)
            if self.indices[row] not in self.grades:
                self.table.selectRow(row)
                return

    def grade(self, correct):
        row = self.table.currentRow()
        if not 0 <= row < len(self.indices):
            return
        self.set_grade(row, correct)
        self.select_next_ungraded(row)
        self.refresh()
        if self.on_grades_changed is not None:
            self.on_grades_changed(self.grades)

    def mark_exact_matches(self):
        for row, index in enumerate(self.indices):
            if index in self.exact_matches and index not in self.grades:
                self.set_grade(row, True)
        self.select_next_ungraded(self.table.currentRow())
        self.refresh()
        if self.on_grades_changed is not None:
            self.on_grades_changed(self.grades)

    def complete_review(self):
        if len(self.grades) != len(self.indices):
            return
        self.session.responses.update(self.grades)
        self.accept()


class ScoreRing(QWidget):
    def __init__(self, results, total, colors):
        super().__init__()
        self.setFixedSize(148, 148)
        self.setAccessibleName(f'{results["score"]:.1f}%, {results["correct"]} of {total} correct')
        self.segments = [
            (results['correct'], colors['correct']),
            (results['incorrect'], colors['incorrect']),
            (results['unanswered'], colors['track']),
        ]
        self.total = total
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        layout.setSpacing(1)
        score = QLabel(f'{results["score"]:.1f}%')
        score.setObjectName('ringScore')
        fraction = QLabel(f'{results["correct"]} / {total}')
        fraction.setObjectName('subtle')
        for label in (score, fraction):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        turn = 360 * 16
        start = 90 * 16
        cumulative = 0
        for count, color in self.segments:
            if not count:
                continue
            cumulative += count
            end = 90 * 16 - round(turn * cumulative / self.total)
            painter.setPen(QPen(QColor(color), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(bounds, start, end - start)
            start = end


class ResultsDialog(QDialog):
    def __init__(self, parent, session, title, elapsed, media_url, accent=DEFAULT_ACCENT, *, open_responses=None, view_history=None, exclusions=None):
        super().__init__(parent)
        self.session = session
        self.open_responses = open_responses or {}
        self.exclusions = exclusions
        self.requested_assessment = None
        self.media_url = media_url
        self.accent = accent
        self.setWindowTitle('Assessment results')
        self.resize(640, 400)
        style_dialog(self, accent)
        dark = is_dark(self)
        colors = {
            'correct': '#4ad180' if dark else '#157347',
            'incorrect': '#ff817d' if dark else '#b02932',
            'track': '#565f6d' if dark else '#c6ceda',
        }
        results = session.results()
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        caption = QLabel(f'Assessment results · {title}')
        caption.setTextFormat(Qt.TextFormat.PlainText)
        caption.setWordWrap(True)
        caption.setObjectName('subtle')
        layout.addWidget(caption)

        overview = QHBoxLayout()
        overview.setSpacing(24)
        layout.addLayout(overview)
        overview.addWidget(ScoreRing(results, len(session.questions), colors))
        details = QVBoxLayout()
        details.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        details.setSpacing(6)
        overview.addLayout(details, 1)
        outcome = QLabel('Passed' if results['passed'] else 'Not passed')
        outcome.setObjectName('heading')
        outcome_color = colors['correct' if results['passed'] else 'incorrect']
        outcome.setStyleSheet(f'color: {outcome_color};')
        details.addWidget(outcome)
        pass_mark = QLabel(
            f'Pass mark: {session.pass_mark}%' if session.pass_mark_unit == 'percent'
            else f'Pass mark: {session.pass_mark} of {len(session.questions)} correct'
        )
        hours, seconds = divmod(elapsed, 3600)
        minutes, seconds = divmod(seconds, 60)
        duration = f'{minutes}m {seconds:02d}s'
        if hours:
            duration = f'{hours}h {duration}'
        time_taken = QLabel(f'Time taken: {duration}')
        for detail in (pass_mark, time_taken):
            detail.setObjectName('subtle')
            details.addWidget(detail)

        layout.addWidget(self.divider())
        metrics = QHBoxLayout()
        metrics.setSpacing(20)
        layout.addLayout(metrics)
        for key in ('correct', 'incorrect', 'unanswered'):
            metric = QVBoxLayout()
            metric.setSpacing(4)
            metrics.addLayout(metric, 1)
            label = QLabel(key.capitalize())
            label.setObjectName('subtle')
            value = QLabel(str(results[key]))
            value.setObjectName('metricValue')
            value.setAccessibleName(f'{results[key]} {key}')
            if key in colors:
                value.setStyleSheet(f'color: {colors[key]};')
            metric.addWidget(label)
            metric.addWidget(value)
        layout.addWidget(self.divider())

        usage = session.hint_summary()
        if usage['hints_used']:
            hint_note = QLabel(f'{results["correct"] - usage["correct_with_hints"]} correct without hints · '
                               f'{usage["correct_with_hints"]} correct with hints · '
                               f'{usage["hints_used"]} hints used')
            hint_note.setWordWrap(True)
            layout.addWidget(hint_note)
        note = QLabel('Assessment results are separate from Anki’s scheduling and review history.')
        note.setObjectName('subtle')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        actions = QHBoxLayout()
        layout.addLayout(actions)
        has_mistakes = bool(results['incorrect'] or results['unanswered'])
        review = QPushButton('Review mistakes' if has_mistakes else 'Review answers')
        review.setObjectName('secondary')
        review.setEnabled(has_mistakes or exclusions is not None)
        review.clicked.connect(self.review_mistakes)
        actions.addWidget(review)
        if view_history is not None:
            history = QPushButton('View history')
            history.setObjectName('secondary')
            history.setAutoDefault(False)
            def open_history():
                requested = view_history(self)
                if requested is not None:
                    self.requested_assessment = requested
                    self.accept()
            history.clicked.connect(open_history)
            actions.addWidget(history)
        actions.addStretch()
        close = QPushButton('Close')
        close.setObjectName('secondary')
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        retry = QPushButton('Try again')
        retry.setObjectName('primary')
        retry.clicked.connect(lambda: self.done(TRY_AGAIN))
        actions.addWidget(retry)

    @staticmethod
    def divider():
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setObjectName('rule')
        return rule

    def review_mistakes(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Review mistakes')
        dialog.resize(680, 520)
        style_dialog(dialog, self.accent)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel('Review mistakes')
        heading.setObjectName('heading')
        layout.addWidget(heading)
        results = self.session.results()
        show_all = QCheckBox('Show all questions')
        show_all.setChecked(not (results['incorrect'] or results['unanswered']))
        show_all.setVisible(self.exclusions is not None)
        layout.addWidget(show_all)
        content = QTextBrowser()
        content.setObjectName('reviewContent')
        content.setOpenLinks(False)
        content.document().setBaseUrl(self.media_url)
        content.document().setDocumentMargin(12)
        layout.addWidget(content)

        audio = AudioLinks()
        dialog.finished.connect(lambda _: stop_audio())

        def refresh():
            audio.tracks.clear()
            blocks = []
            try:
                excluded = self.exclusions.store.ids() if self.exclusions is not None else set()
            except (OSError, sqlite3.Error):
                excluded = None
            for index, question in enumerate(self.session.questions):
                response = self.session.responses.get(index)
                correct = response is not None and self.session.grade(index, response)
                if correct and not show_all.isChecked():
                    continue
                if response is None:
                    answer = 'Unanswered'
                elif isinstance(response, bool):
                    answer = open_answer_text(self.open_responses[index]) if index in self.open_responses else (
                        'Marked correct' if response else 'Marked incorrect')
                else:
                    answer = ' / '.join(audio.field(question.options[option]) for option in response)
                block = (
                    f'<p><b>Question {index + 1}</b></p><p>{audio.field(question.prompt)}</p>'
                    f'<p><b>Your answer:</b> {answer}<br>'
                    f'<b>Correct answer:</b> {" / ".join(audio.field(answer) for answer in question.answers)}</p>'
                )
                if question.generated:
                    block += '<p>Automatically generated options may be ambiguous or unrelated.</p>'
                if index in self.session.hint_levels:
                    block += f'<p>Hints used: {self.session.hint_levels[index]}</p>'
                if question.explanation:
                    block += f'<p>{audio.field(question.explanation)}</p>'
                if question.source:
                    block += f'<p>{audio.field(question.source)}</p>'
                if self.exclusions is not None and excluded is not None:
                    note_id = self.exclusions.note_id(question)
                    if note_id is not None:
                        label = 'Excluded from exams · Restore' if note_id in excluded else 'Exclude from exams'
                        block += f'<p><a href="exam-exclusion:{index}">{label}</a></p>'
                blocks.append(block)
            position = content.verticalScrollBar().value()
            content.setHtml('<hr>'.join(blocks))
            content.verticalScrollBar().setValue(position)
            label = 'Review answers' if show_all.isChecked() else 'Review mistakes'
            heading.setText(label)
            dialog.setWindowTitle(label)

        def toggle(url):
            if audio.clicked(url):
                return
            if self.exclusions is None or url.scheme() != 'exam-exclusion':
                return
            try:
                index = int(url.path())
                if not 0 <= index < len(self.session.questions):
                    return
                self.exclusions.toggle(self.session.questions[index])
            except (OSError, sqlite3.Error, ValueError):
                showInfo('Could not update the excluded question.', parent=dialog)
            refresh()

        content.anchorClicked.connect(toggle)
        show_all.toggled.connect(refresh)
        refresh()
        back = QPushButton('Back to results')
        back.setObjectName('secondary')
        back.clicked.connect(dialog.accept)
        layout.addWidget(back, 0, Qt.AlignmentFlag.AlignRight)
        dialog.exec()
        dialog.deleteLater()
