"""Create a larger question bank inside the disposable Anki test profile."""

from anki.consts import CARD_TYPE_REV, QUEUE_TYPE_REV
from aqt.qt import QByteArray, QBuffer, QColor, QImage, QIODevice, QPainter, QPoint, QPolygon, Qt


BANK = 'Life in the UK · Practice Lab'
SUBDECKS = ('Mock 01 · Government', 'Mock 02 · Geography and culture', 'Mock 03 · Mixed format')
TOP_LAPSES = 'In which city is the Senedd building located?'
REVERSE_PROMPT = 'What is the capital of Northern Ireland?'
SHORTEST_INTERVAL = 'Which two are Crown Dependencies?'
INVALID_PROMPT = 'Fixture with a malformed answer key'
CUSTOM_FIELDS = ('Prompt', 'First', 'Second', 'Third', 'Key', 'Rationale', 'Reference')
CUSTOM_MAPPING = {
    'question': 'Prompt', 'answer': 'Key', 'options': ['First', 'Second', 'Third'],
    'format': 'auto', 'explanation': 'Rationale', 'source': 'Reference',
}
SOURCE = 'Exam Mode Practice Lab'
MATERIAL_FIELDS = ['Question'] + [f'Option {letter}' for letter in 'ABCDEFGHIJ'] + [
    'Correct answers', 'Explanation', 'Source',
]


def make_note_type(collection, name, fields, front, back):
    models = collection.models
    model = models.new(name)
    for field in fields:
        models.add_field(model, models.new_field(field))
    template = models.new_template('Question')
    template['qfmt'] = front
    template['afmt'] = back
    models.add_template(model, template)
    models.add(model)
    return model


def shape_image(collection, shape):
    image = QImage(96, 72, QImage.Format.Format_RGB32)
    image.fill(QColor('#e7eef9'))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor('#345991'))
    painter.setPen(Qt.PenStyle.NoPen)
    if shape == 'triangle':
        painter.drawPolygon(QPolygon([QPoint(48, 12), QPoint(20, 60), QPoint(76, 60)]))
    else:
        painter.drawRect(25, 13, 46, 46)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, 'PNG')
    buffer.close()
    filename = collection.media.write_data(f'exam-mode-{shape}.png', bytes(data))
    return f'<img src="{filename}" alt="{shape}">'


def populate_complex_decks(collection):
    material = make_note_type(
        collection, 'Practice Lab · Material-style Multiple Choice', MATERIAL_FIELDS,
        '{{Question}}' + ''.join(
            f'{{{{#{field}}}}}<div>{{{{{field}}}}}</div>{{{{/{field}}}}}' for field in MATERIAL_FIELDS[1:11]
        ),
        '{{FrontSide}}<hr id=answer>{{Correct answers}}<div>{{Explanation}}</div><div>{{Source}}</div>',
    )
    custom = make_note_type(
        collection, 'Practice Lab · Custom Choices', CUSTOM_FIELDS,
        '{{Prompt}}<div>{{First}}</div><div>{{Second}}</div><div>{{Third}}</div>',
        '{{FrontSide}}<hr id=answer>{{Key}}<div>{{Rationale}}</div>',
    )
    basic = collection.models.by_name('Basic')
    reverse = collection.models.by_name('Basic (and reversed card)')
    recall = make_note_type(
        collection, 'Practice Lab · Recall with explanation', ['Front', 'Back', 'Explanation', 'Source'],
        '{{Front}}', '{{FrontSide}}<hr id=answer>{{Back}}<div>{{Explanation}}</div><div>{{Source}}</div>',
    )

    def add(model, deck, fields):
        note = collection.new_note(model)
        for field, value in fields.items():
            note[field] = value
        collection.add_note(note, deck)
        return note

    def choice(deck, prompt, options, answer, explanation='', source=''):
        fields = dict(zip(MATERIAL_FIELDS[1:11], options))
        fields.update(Question=prompt, Explanation=explanation, Source=source)
        fields['Correct answers'] = answer
        return add(material, deck, fields)

    decks = [collection.decks.id(f'{BANK}::{name}') for name in SUBDECKS]
    triangle = shape_image(collection, 'triangle')
    square = shape_image(collection, 'square')
    government, geography, mixed = decks
    highest = choice(government, TOP_LAPSES, ['Cardiff', 'Swansea', 'Newport'], 'A',
                     'The Senedd building is in <b>Cardiff Bay</b>.', SOURCE)
    choice(government, 'Which chamber of the UK Parliament is elected?', ['House of Lords', 'House of Commons'], 'B',
           'Voters elect MPs to the House of Commons.', SOURCE)
    choice(government, 'The House of Lords is one of the two chambers of Parliament.', ['True', 'False'], 'A')
    choice(government, 'Which title is used for a member of the House of Commons?', ['MP', 'MSP', 'MLA'], 'A')
    add(recall, government, {'Front': 'What does MP stand for?', 'Back': 'Member of Parliament',
                             'Explanation': 'An MP represents a constituency in the House of Commons.', 'Source': SOURCE})
    add(basic, government, {'Front': 'What does UK stand for?', 'Back': 'United Kingdom'})

    fastest = choice(geography, SHORTEST_INTERVAL, ['Isle of Man', 'Isle of Wight', 'Jersey', 'Anglesey'], 'A,C',
                     'The Isle of Man and Jersey are Crown Dependencies. Guernsey is the third.', SOURCE)
    reversed_note = add(reverse, geography, {'Front': REVERSE_PROMPT, 'Back': 'Belfast'})
    choice(geography, 'Which country has Edinburgh as its capital?', ['Wales', 'Scotland', 'England'], 'B')
    choice(geography, 'Which playwright wrote Macbeth?', ['William Shakespeare', 'Oscar Wilde', 'George Bernard Shaw'], 'A')
    choice(geography, 'Which two cities are in Scotland?', ['Glasgow', 'York', 'Dundee', 'Bath'], 'A,C')
    add(basic, geography, {'Front': 'Which river runs through central London?', 'Back': 'The Thames'})

    choice(mixed, 'Which image shows a shape with three sides?', [square, triangle], 'B',
           f'The triangle has three sides.<br>{triangle}', SOURCE)
    choice(mixed, 'Which number is written as X in Roman numerals?', [str(value) for value in range(1, 11)],
           'J', 'X represents ten.', SOURCE)
    choice(mixed, 'Choose the pair of even numbers from the available positions.',
           ['2', '', '3', '', '6'], 'A,E', 'Both 2 and 6 are divisible by two.')
    add(custom, mixed, dict(zip(CUSTOM_FIELDS, (
        'Which sport is played at Wimbledon?', 'Cricket', 'Tennis', 'Rugby', 'Tennis',
        'Wimbledon hosts an annual tennis tournament.', SOURCE,
    ))))
    choice(mixed, 'A fortnight is fourteen days.', ['True', 'False'], 'A')
    add(recall, mixed, {'Front': 'How many days are in a leap year?', 'Back': '366',
                       'Explanation': 'February has 29 days in a leap year.'})

    review_cards = []
    for deck_index, deck in enumerate(decks):
        for offset in range(18):
            hours = 2 + deck_index * 18 + offset
            minutes = hours * 60
            options = [str(minutes - 60), str(minutes + 60)]
            position = offset % 3
            options.insert(position, str(minutes))
            answer = 'ABC'[position]
            note = choice(deck, f'How many minutes are in {hours} hours?', options, answer,
                          f'Multiply {hours} by 60.', SOURCE)
            if offset % 3 != 0:
                card, = note.cards()
                card.lapses = offset % 7
                card.ivl = 3 + offset
                review_cards.append(card)

    top_card, = highest.cards()
    top_card.lapses, top_card.ivl = 15, 7
    fast_card, = fastest.cards()
    fast_card.lapses, fast_card.ivl = 0, 1
    _, reverse_card = reversed_note.cards()
    reverse_card.lapses, reverse_card.ivl = 12, 2
    review_cards.extend((top_card, fast_card, reverse_card))
    for card in review_cards:
        card.type = CARD_TYPE_REV
        card.queue = QUEUE_TYPE_REV
        card.due = collection.sched.today
        card.reps = 2 * card.lapses + 2
    collection.update_cards(review_cards)

    diagnostics = collection.decks.id(f'{BANK}::{SUBDECKS[2]}::Diagnostics')
    choice(diagnostics, INVALID_PROMPT, ['A valid option', 'Another valid option'], 'Z')
