"""Profile-local exam presets, deck settings and appearance."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


ACCENTS = {
    # Name: button background, light accent, dark accent
    'Slate': ('#536578', '#4f6277', '#aabdd2'),
    'Blue': ('#285dc9', '#255bc7', '#86afff'),
    'Teal': ('#08776e', '#08736a', '#59d8c8'),
    'Purple': ('#6932c8', '#6932c8', '#bf9aff'),
    'Pink': ('#ac165d', '#ac165d', '#ff8bbb'),
    'Orange': ('#a34d05', '#9a4502', '#ffb270'),
}
DEFAULT_ACCENT = 'Blue'
DEFAULT_RULES = {
    'count': 24,
    'mark_unit': 'percent',
    'mark': 75,
    'minutes': 0,
    'question_order': 'random',
    'order_field': '',
    'order_direction': 'asc',
    'shuffle_options': True,
    'recall': False,
    'require_all': False,
    'open_mode': 'auto',
    'hints': 'practice',
}


def normalize_rules(values):
    """A complete, valid rule snapshot, including old random_order presets."""
    values = values if isinstance(values, dict) else {}
    rules = {key: values.get(key, default) if type(values.get(key)) is type(default) else default
             for key, default in DEFAULT_RULES.items()}
    if 'question_order' not in values and values.get('random_order') is False:
        rules['question_order'] = 'oldest_added'
    if rules['question_order'] not in ('random', 'most_lapses', 'shortest_interval', 'oldest_added', 'latest_added', 'card_position', 'custom_field'):
        rules['question_order'] = DEFAULT_RULES['question_order']
    if rules['open_mode'] not in ('auto', 'type', 'free', 'generated'):
        rules['open_mode'] = 'auto'
    if rules['hints'] not in ('practice', 'always', 'never'):
        rules['hints'] = 'practice'
    if rules['order_direction'] not in ('asc', 'desc'):
        rules['order_direction'] = 'asc'
    rules['count'] = min(100000, max(1, rules['count']))
    rules['minutes'] = min(1440, max(0, rules['minutes']))
    if rules['mark_unit'] not in ('percent', 'answers'):
        rules['mark_unit'] = 'percent'
    rules['mark'] = min(rules['count'] if rules['mark_unit'] == 'answers' else 100, max(0, rules['mark']))
    return rules


class ExamSettings:
    def __init__(self, profile_directory):
        self.path = Path(profile_directory) / 'exam-mode-settings.json'
        try:
            self.data = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            self.data = {}
        if not isinstance(self.data, dict):
            raise ValueError('Expected an exam settings object.')
        # Legacy default preset selection is no longer used.
        self.data.pop('default_preset', None)

    @property
    def accent(self):
        accent = self.data.get('accent')
        return accent if isinstance(accent, str) and accent in ACCENTS else DEFAULT_ACCENT

    @property
    def presets(self):
        presets = self.data.get('presets', {})
        if not isinstance(presets, dict):
            return {}
        return {name: {key: value for key, value in rules.items() if key != 'mode'}
                for name, rules in presets.items() if name and isinstance(rules, dict)}

    @property
    def default_rules(self):
        return normalize_rules(self.data.get('default_rules'))

    @property
    def default_mode(self):
        mode = self.data.get('default_mode')
        return mode if mode in ('practice', 'exam') else 'practice'

    @property
    def show_recent_assessments(self):
        return self.data.get('show_recent_assessments', True) is not False

    @property
    def remember_deck_enabled(self):
        return self.data.get('remember_deck', True) is not False

    def validate_preset_name(self, name):
        name = name.strip()
        if not name or name.casefold() in ('custom', 'no preset'):
            raise ValueError('Choose a nonempty name other than Custom or No preset.')
        return name

    def put_preset(self, name, rules):
        name = self.validate_preset_name(name)
        presets = self.presets
        presets[name] = normalize_rules(rules)
        self.save(presets=presets)

    def rename_preset(self, old_name, new_name):
        new_name = self.validate_preset_name(new_name)
        presets = self.presets
        if old_name not in presets:
            raise ValueError('Preset not found.')
        if old_name == new_name:
            return
        if new_name in presets:
            raise ValueError('That preset name already exists.')
        presets[new_name] = presets.pop(old_name)
        self.save(presets=presets)

    def delete_preset(self, name):
        presets = self.presets
        if name not in presets:
            return
        del presets[name]
        self.save(presets=presets)

    def deck_rules(self, deck_id):
        decks = self.data.get('deck_rules', {})
        if not isinstance(decks, dict):
            return {}
        rules = decks.get(str(deck_id), {})
        return dict(rules) if isinstance(rules, dict) else {}

    def remember_deck(self, deck_id, rules):
        if not self.remember_deck_enabled:
            return
        decks = self.data.get('deck_rules', {})
        decks = dict(decks) if isinstance(decks, dict) else {}
        # Store a snapshot rather than a preset reference so future preset edits
        # never change the settings last used for a deck.
        decks[str(deck_id)] = {
            key: value for key, value in rules.items() if key in DEFAULT_RULES or key == 'mode'
        }
        self.save(deck_rules=decks)

    def save(self, **changes):
        updated = {**self.data, **changes}
        temporary_path = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                temporary_path = Path(stream.name)
                json.dump(updated, stream, ensure_ascii=False, indent=2)
            temporary_path.replace(self.path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        self.data = updated
