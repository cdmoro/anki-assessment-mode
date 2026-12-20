"""Read Anki notes and turn them into in-memory exam questions."""

from dataclasses import replace
from decimal import Decimal
from html import unescape
import re

from .audio import strip_audio

from .engine import normalize


def question_rows(collection, deck_ids, question_order='oldest_added'):
    if not deck_ids:
        return []

    placeholders = ','.join('?' for _ in deck_ids)
    # Rank sibling cards in the selected decks together, while keeping one question per note.
    order_by = {
        'most_lapses': 'MAX(lapses) DESC, MIN(id)',
        'shortest_interval': 'MIN(NULLIF(ivl, 0)) ASC NULLS LAST, MIN(id)',
        'latest_added': 'MIN(id) DESC',
    }.get(question_order, 'MIN(id)')
    return collection.db.all(
        f'SELECT nid, MIN(id) FROM cards WHERE did IN ({placeholders}) '
        f'GROUP BY nid ORDER BY {order_by}',
        *deck_ids,
    )



def field_names(collection, deck_ids=None):
    """Names from all note types represented in the selected deck scope."""
    if deck_ids is None:
        rows = collection.db.all('SELECT MIN(id) FROM notes GROUP BY mid')
    elif not deck_ids:
        return []
    else:
        placeholders = ','.join('?' for _ in deck_ids)
        rows = collection.db.all(
            f'SELECT MIN(notes.id) FROM notes JOIN cards ON cards.nid = notes.id '
            f'WHERE cards.did IN ({placeholders}) GROUP BY notes.mid', *deck_ids,
        )
    return sorted({name for (nid,) in rows for name in collection.get_note(nid).keys()}, key=lambda name: (name.casefold(), name))


def natural_key(html):
    text = unescape(re.sub(r'<[^>]*>', '', strip_audio(html))).strip().casefold()
    if not text:
        return None
    if re.fullmatch(r'[+-]?\d+(?:\.\d+)?', text):
        return (0, Decimal(text))
    # Mixed text and numbers (Chapter 2, Chapter 10), with comparable token types.
    parts = tuple((0, Decimal(part)) if part.isdecimal() else (1, part)
                  for part in re.split(r'(\d+)', text))
    return (1, parts)


def card_positions(collection, deck_ids):
    """Use current new-card positions, or the recorded original position for studied cards."""
    if not deck_ids:
        return {}
    placeholders = ','.join('?' for _ in deck_ids)
    positions = {}
    for nid, cid in collection.db.all(
        f'SELECT nid, id FROM cards WHERE did IN ({placeholders})', *deck_ids,
    ):
        card = collection.get_card(cid)
        if card.type == 0:
            position = card.odue if card.odid else card.due
        else:
            position = getattr(card, 'original_position', None)
        if position is not None and position >= 0:
            positions[nid] = min(positions.get(nid, position), position)
    return positions


def load_questions(collection, deck_ids, mapping_for, question_order='oldest_added', *,
                   excluded_note_ids=(), order_field='', order_direction='asc'):
    excluded = set(excluded_note_ids)
    rows = question_rows(collection, deck_ids, question_order)
    placeholders = ','.join('?' for _ in deck_ids)
    card_decks = dict(collection.db.all(
        f'SELECT id, did FROM cards WHERE did IN ({placeholders})', *deck_ids,
    )) if deck_ids else {}
    questions = []
    mappings = {}
    sort_keys = {}
    skipped = 0
    for note_id, card_id in rows:
        if note_id in excluded:
            continue
        note = collection.get_note(note_id)
        note_type_id = note.mid
        if note_type_id not in mappings:
            mappings[note_type_id] = mapping_for(note)
        mapping = mappings[note_type_id]
        if mapping is None:
            skipped += 1
            continue
        try:
            fields = dict(note.items())
            questions.append(replace(normalize(card_id, fields, mapping), note_id=note_id, note_type_id=note_type_id,
                                     deck_id=card_decks.get(card_id), tags=tuple(getattr(note, 'tags', ()))))
            if question_order == 'custom_field':
                sort_keys[note_id] = natural_key(fields.get(order_field, ''))
        except ValueError:
            skipped += 1
    if question_order == 'card_position':
        sort_keys = card_positions(collection, deck_ids)
    if question_order in ('card_position', 'custom_field'):
        ranked = [question for question in questions if sort_keys.get(question.note_id) is not None]
        missing = [question for question in questions if sort_keys.get(question.note_id) is None]
        # Stable sort preserves creation order for ties in both directions.
        ranked.sort(key=lambda question: sort_keys[question.note_id], reverse=order_direction == 'desc')
        questions = ranked + missing
    return questions, skipped



def bank_counts(collection, deck_ids, mapping_for, excluded_note_ids):
    """Noninteractive preview: distinguish unmapped from invalid and manual exclusions."""
    excluded = set(excluded_note_ids)
    counts = dict(compatible=0, incompatible=0, unmapped=0, excluded=0, excluded_compatible=0,
                  excluded_incompatible=0, excluded_unmapped=0)
    mappings = {}
    for nid, cid in question_rows(collection, deck_ids):
        note = collection.get_note(nid)
        if note.mid not in mappings:
            mappings[note.mid] = mapping_for(note)
        mapping = mappings[note.mid]
        if mapping is None:
            kind = 'unmapped'
        else:
            try:
                normalize(cid, dict(note.items()), mapping)
            except ValueError:
                kind = 'incompatible'
            else:
                kind = 'compatible'
        counts[kind] += 1
        if nid in excluded:
            counts['excluded'] += 1
            counts['excluded_' + kind] += 1
    return counts
