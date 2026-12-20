"""Select one deck; the question bank includes its descendants."""

from aqt.qt import QComboBox, Qt


class DeckPicker(QComboBox):
    def __init__(self, deck_names):
        super().__init__()
        self.setAccessibleName('Deck')
        self.setToolTip('Selecting a parent deck includes its subdecks.')
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(18)
        self.addItem('Select a deck', None)
        for deck in deck_names:
            self.addItem(deck.name, deck.id)
            self.setItemData(self.count() - 1, deck.name, Qt.ItemDataRole.ToolTipRole)
