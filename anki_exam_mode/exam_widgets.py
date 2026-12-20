"""Reusable Qt widgets and colors for the exam dialogs."""

from aqt.qt import (
    QColor, QFrame, QHBoxLayout, QLabel, QLayout, QPalette, QPushButton, QSizePolicy, QTextBrowser,
    QTextCursor, QTextLength, Qt, QVBoxLayout,
)

from .settings import ACCENTS, DEFAULT_ACCENT


class FieldView(QTextBrowser):
    """Render note HTML at its natural height inside the exam's scroll area."""

    def __init__(self, html, media_url, font_size, weight, *, centered=False):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        document = self.document()
        document.setBaseUrl(media_url)
        document.setDocumentMargin(0)
        font = self.font()
        font.setPixelSize(font_size)
        font.setWeight(weight)
        document.setDefaultFont(font)
        if centered:
            option = document.defaultTextOption()
            option.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            document.setDefaultTextOption(option)
        self.setHtml(html)
        block = document.begin()
        while block.isValid():
            fragment_iterator = block.begin()
            while not fragment_iterator.atEnd():
                fragment = fragment_iterator.fragment()
                image = fragment.charFormat().toImageFormat()
                if image.isValid() and hasattr(image, 'setMaximumWidth'):
                    image.setMaximumWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
                    cursor = QTextCursor(document)
                    cursor.setPosition(fragment.position())
                    cursor.setPosition(fragment.position() + fragment.length(), QTextCursor.MoveMode.KeepAnchor)
                    cursor.setCharFormat(image)
                fragment_iterator += 1
            block = block.next()
        document.documentLayout().documentSizeChanged.connect(self.fit_content)
        self.fit_content()

    def fit_content(self, size=None):
        height = (size or self.document().size()).height()
        self.setFixedHeight(int(height + 0.99))


class AnswerCard(QPushButton):
    def __init__(self, label, content=None, single=True, symbol=None, *, binary=False):
        super().__init__()
        self.setObjectName('answerCard')
        self.setAutoDefault(False)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setAccessibleName(label if symbol else content.toPlainText().replace('\ufffc', '').strip() or f'Option {label.rstrip(".")}')
        self._generic_binary = binary and not symbol
        self.setProperty('binary', binary or bool(symbol))
        if symbol:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(12, 14, 12, 14)
            icon = QLabel(symbol)
            icon.setObjectName('binaryIcon')
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            name = QLabel(label)
            name.setObjectName('binaryLabel')
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            for widget in (icon, name):
                widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                layout.addWidget(widget)
            self.setMinimumHeight(100)
        else:
            if binary:
                # Keep feedback below the option so it does not squeeze its text
                # or image into the narrow column after verification.
                outer = QVBoxLayout(self)
                outer.setContentsMargins(14, 12, 16, 12)
                outer.setSpacing(6)
                outer.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
                layout = QHBoxLayout()
                outer.addLayout(layout, 1)
            else:
                layout = QHBoxLayout(self)
                layout.setContentsMargins(14, 12, 16, 12)
            layout.setSpacing(12)
            self.indicator = QLabel()
            self.indicator.setObjectName('answerIndicator')
            self.indicator.setFixedSize(18, 18)
            self.indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.indicator.setProperty('single', single)
            self.indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(self.indicator)
            prefix = QLabel(label)
            prefix.setObjectName('optionPrefix')
            prefix.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(prefix)
            layout.addWidget(content, 1)
            if not binary:
                self.setMinimumHeight(52)
            self.toggled.connect(lambda selected: self.paint_indicator(selected, single))

    def sizeHint(self):
        if getattr(self, '_generic_binary', False) and self.layout() is not None:
            hint = self.layout().sizeHint()
            hint.setHeight(max(hint.height(), 100))
            return hint
        return super().sizeHint()

    def minimumSizeHint(self):
        if getattr(self, '_generic_binary', False) and self.layout() is not None:
            hint = self.layout().minimumSize()
            hint.setHeight(max(hint.height(), 100))
            return hint
        return super().minimumSizeHint()

    def paint_indicator(self, selected, single):
        self.indicator.setText(('●' if single else '✓') if selected else '')
        self.indicator.setProperty('selected', selected)
        self.indicator.style().unpolish(self.indicator)
        self.indicator.style().polish(self.indicator)

    def show_result(self, correct):
        self.setProperty('result', 'correct' if correct else 'incorrect')
        text = 'Correct answer' if correct else 'Your answer'
        marker = QLabel(f'✓ {text}' if correct else f'✕ {text}')
        marker.setObjectName('answerResult')
        marker.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layout().addWidget(marker)
        self.setAccessibleName(f'{self.accessibleName()}, {text}')


def is_dark(widget):
    return widget.palette().color(QPalette.ColorRole.Window).lightness() < 128


def style_dialog(dialog, accent_name=DEFAULT_ACCENT, *, native_background=False):
    dark = is_dark(dialog)
    primary, light_accent, dark_accent = ACCENTS[accent_name]
    accent = dark_accent if dark else light_accent
    hover = QColor(primary).darker(115).name()
    if dark:
        base, surface, border = '#202225', '#292c30', '#454b54'
        text, muted = '#f4f5f7', '#b9c0ca'
        correct, incorrect = '#17452e', '#572d35'
        correct_text, incorrect_text = '#a5ecc0', '#ffb5bb'
    else:
        base, surface, border = '#f7f8fb', '#ffffff', '#d5dce6'
        text, muted = '#172235', '#526078'
        correct, incorrect = '#d9f4e4', '#fbe3e5'
        correct_text, incorrect_text = '#14603a', '#921e30'
    if native_background:
        base = dialog.palette().color(QPalette.ColorRole.Window).name()
    selected = QColor(accent)
    selected.setAlpha(40 if dark else 23)
    dialog.setObjectName('examWindow')
    dialog.setStyleSheet(f'''
        QDialog#examWindow {{ background: {base}; color: {text}; }}
        QLabel {{ color: {text}; }}
        QLabel#heading {{ font-size: 21px; font-weight: 700; }}
        QLabel#ringScore, QLabel#metricValue {{ font-size: 30px; font-weight: 700; }}
        QLabel#subtle {{ color: {muted}; font-size: 13px; }}
        QLabel#timer {{ color: {text}; font-size: 15px; font-weight: 600; }}
        QLabel#binaryIcon {{ color: {accent}; font-size: 25px; font-weight: 600; }}
        QLabel#binaryLabel {{ color: {text}; font-size: 16px; font-weight: 600; }}
        QLabel#optionPrefix {{ color: {muted}; font-size: 14px; }}
        QLabel#answerIndicator {{ border: 1px solid {muted}; border-radius: 4px; color: {accent}; font-weight: 700; }}
        QLabel#answerIndicator[single="true"] {{ border-radius: 9px; }}
        QLabel#answerIndicator[selected="true"] {{ border-color: {accent}; background: {selected.name(QColor.NameFormat.HexArgb)}; }}
        QScrollArea#questions, QWidget#questionBody {{
            background: {base}; border: 0; color: {text};
        }}
        QTextBrowser#examField {{ background: transparent; border: 0; color: {text}; }}
        QFrame#practiceFeedback {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
        QTextBrowser#reviewContent {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; color: {text}; }}
        QFrame#rule {{ border: 0; background: {border}; }}
        QProgressBar#examProgress {{ border: 0; border-radius: 2px; background: {border}; }}
        QProgressBar#examProgress::chunk {{ border-radius: 2px; background: {accent}; }}
        QPushButton#modeSegment {{
            padding: 6px 12px; background: {surface}; color: {text}; border: 1px solid {border};
        }}
        QPushButton#modeSegment[segment="first"] {{ border-top-left-radius: 6px; border-bottom-left-radius: 6px; }}
        QPushButton#modeSegment[segment="last"] {{ border-top-right-radius: 6px; border-bottom-right-radius: 6px; }}
        QPushButton#modeSegment:checked {{ background: {primary}; color: white; border-color: {primary}; font-weight: 600; }}
        QPushButton#modeSegment:focus {{ border-color: {accent}; }}
        QPushButton#answerCard, QPushButton#secondary, QPushButton#questionLink, QPushButton#primary {{
            background: {surface}; color: {text}; border: 1px solid {border}; border-radius: 8px;
        }}
        QPushButton#primary, QPushButton#secondary {{ padding: 8px 13px; font-weight: 600; }}
        QPushButton#primary {{ background: {primary}; color: white; border-color: {primary}; }}
        QPushButton#primary:hover {{ background: {hover}; }}
        QPushButton#primary:focus {{ border: 2px solid {text}; }}
        QPushButton#primary:disabled, QPushButton#secondary:disabled {{
            background: {base}; color: {muted}; border-color: {border};
        }}
        QPushButton#answerCard:hover, QPushButton#answerCard:focus, QPushButton#secondary:hover,
        QPushButton#secondary:focus, QPushButton#questionLink:hover, QPushButton#questionLink:focus {{
            border-color: {accent};
        }}
        QPushButton#answerCard:checked, QPushButton#secondary:checked {{
            background: {selected.name(QColor.NameFormat.HexArgb)}; border-color: {accent};
        }}
        QPushButton#answerCard[eliminated="true"] {{ background: {base}; border-color: {border}; border-style: dashed; }}
        QPushButton#answerCard[eliminated="true"] QLabel {{ color: {muted}; }}
        QPushButton#answerCard[result="correct"] {{ background: {correct}; border-color: {correct_text}; }}
        QPushButton#answerCard[result="incorrect"] {{ background: {incorrect}; border-color: {incorrect_text}; }}
        QPushButton#answerCard[result="correct"] QLabel#answerResult {{ color: {correct_text}; font-weight: 600; }}
        QPushButton#answerCard[result="incorrect"] QLabel#answerResult {{ color: {incorrect_text}; font-weight: 600; }}
        QPushButton#questionLink[grade="correct"] {{
            background: {correct}; color: {correct_text}; border-color: {correct_text};
        }}
        QPushButton#questionLink[grade="incorrect"] {{
            background: {incorrect}; color: {incorrect_text}; border-color: {incorrect_text};
        }}
        QPushButton#questionLink[compact="true"] {{ font-size: 10px; }}
        QPushButton#answerCard:checked:focus, QPushButton#secondary:focus,
        QPushButton#questionLink[current="true"] {{ border: 2px solid {accent}; }}
        QPushButton#questionLink[current="true"] {{ font-weight: 700; }}
        QPushButton#questionLink:focus {{ border: 2px solid {text}; }}
    ''')
