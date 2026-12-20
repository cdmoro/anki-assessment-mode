"""Store field mappings in a profile-local file outside the collection."""

import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


MAPPING_FILENAME = 'exam-mode-field-mappings.json'
ANSWER_FORMATS = {
    'auto': 'Auto-detect',
    'letters': 'Letters (A, B, C)',
    'numbers': 'Numbers (1, 2, 3)',
    'text': 'Option text',
}


def normalized_name(name):
    return re.sub(r'[\s_-]+', '', name).casefold()


def find_field(fields, *aliases):
    """Prefer specific aliases; never guess between equivalent field names."""
    for alias in aliases:
        matches = [name for name in fields if normalized_name(name) == normalized_name(alias)]
        if matches:
            return matches[0] if len(matches) == 1 else None
    return None


def indexed_option_position(name):
    match = re.fullmatch(r'(?:option|choice)[\s_-]*([a-z]|[0-9]{1,2})',
                         name.strip(), re.IGNORECASE | re.ASCII)
    if not match:
        return None
    index = match[1].upper()
    position = int(index) - 1 if index.isdigit() else ord(index) - ord('A')
    return position if 0 <= position < 26 else None


def option_slots(fields):
    """Recognize indexed options without losing gaps or guessing at duplicates."""
    by_position = {}
    for name in fields:
        position = indexed_option_position(name)
        if position is not None:
            by_position.setdefault(position, []).append(name)
    slots = []
    for position in range(max(by_position, default=-1) + 1):
        candidates = by_position.get(position, [])
        slots.append(candidates[0] if len(candidates) == 1 else '')
    return slots


def suggested_mapping(fields):
    """Offer even incomplete mappings for the user to confirm or correct."""
    options = option_slots(fields)
    key = find_field(fields, 'Correct answers', 'Correct answer key', 'Answer key', 'Key')
    is_choice = bool(options) or key is not None
    roles = {
        'question': find_field(fields, 'Question', 'Prompt', 'Front'),
        'answer': key or find_field(fields, 'Correct answer', 'Answer', 'Back'),
        'explanation': find_field(fields, 'Explanation', 'Rationale'),
        'source': find_field(fields, 'Source', 'Reference'),
        'hint': find_field(fields, 'Hint'),
    }
    mapping = {role: name for role, name in roles.items() if name is not None}
    if is_choice:
        mapping.update(options=options, format='auto')
    return mapping


def known_mapping(fields):
    """Keep established mappings automatic; new naming patterns need confirmation."""
    extras = {role.lower(): field for role in ('Explanation', 'Source', 'Hint')
              if (field := find_field(fields, role)) is not None}
    options = option_slots(fields)
    canonical_options = all(
        name == f'Option {chr(ord("A") + position)}'
        for name in fields if (position := indexed_option_position(name)) is not None
    )
    if (
        find_field(fields, 'Question') == 'Question'
        and find_field(fields, 'Correct answers') == 'Correct answers'
        and any(options) and canonical_options
    ):
        return {'question': 'Question', 'answer': 'Correct answers', **extras,
                'options': options, 'format': 'letters'}
    if (
        find_field(fields, 'Front') == 'Front'
        and find_field(fields, 'Back') == 'Back'
        and not options
        and not find_field(fields, 'Correct answers', 'Correct answer key', 'Answer key', 'Key')
    ):
        return {'question': 'Front', 'answer': 'Back', **extras}
    return None


def valid_mapping(mapping, fields):
    if not isinstance(mapping, dict):
        return False
    options = mapping.get('options', [])
    separator = mapping.get('separator')
    return (
        all(mapping.get(role) in fields for role in ('question', 'answer'))
        and all(role not in mapping or mapping[role] in fields for role in ('explanation', 'source', 'hint'))
        and isinstance(options, list)
        and all(name == '' or name in fields for name in options)
        and len({name for name in options if name}) == sum(bool(name) for name in options)
        and mapping.get('format', 'letters') in ANSWER_FORMATS
        and (separator is None or isinstance(separator, str) and bool(separator))
    )


class MappingStore:
    def __init__(self, profile_directory):
        self.path = Path(profile_directory) / MAPPING_FILENAME
        try:
            self.mappings = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            self.mappings = {}
        if not isinstance(self.mappings, dict):
            raise ValueError('Expected a mapping object in the field mappings file.')

    def get(self, note_type_id):
        return self.mappings.get(str(note_type_id))

    def save(self, note_type_id, mapping):
        updated = {**self.mappings, str(note_type_id): mapping}
        temporary_path = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                temporary_path = Path(stream.name)
                json.dump(updated, stream, ensure_ascii=False, indent=2)
            temporary_path.replace(self.path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        self.mappings = updated
