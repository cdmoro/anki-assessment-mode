"""Independent, in-memory assessment engine."""
from dataclasses import dataclass, replace
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from math import log1p
import random
import re
from unicodedata import decimal, normalize as unicode_normalize
from html import unescape
from hashlib import sha256
from typing import Optional

@dataclass(frozen=True)
class Question:
    card_id: int
    prompt: str
    answers: tuple[str, ...]
    options: tuple[str, ...] = ()
    correct_indices: tuple[int, ...] = ()
    explanation: str = ''
    source: str = ''
    key_format: str = ''
    key_separators: tuple[str, ...] = ()
    note_id: Optional[int] = None
    note_type_id: Optional[int] = None
    hint: str = ''
    deck_id: Optional[int] = None
    tags: tuple[str, ...] = ()
    generated: bool = False


def normalize(card_id, fields, mapping):
    def field(role):
        return fields.get(mapping.get(role, ''), '').strip()
    prompt, answer = field('question'), field('answer')
    if not prompt or not answer:
        raise ValueError('Missing question or answer')
    slots = [(i, fields.get(name, '').strip()) for i, name in enumerate(mapping.get('options', []))]
    slots = [(i, value) for i, value in slots if value]
    if not slots:
        return Question(card_id, prompt, (answer,), explanation=field('explanation'), source=field('source'), hint=field('hint'))
    correct, mode, separators = parse_answer_key(answer, slots, mapping.get('format', 'letters'), mapping.get('separator'))
    options = tuple(v for _, v in slots)
    return Question(
        card_id, prompt, tuple(options[i] for i in correct), options, correct,
        field('explanation'), field('source'), mode, separators, hint=field('hint'),
    )


def correct_options(answer, slots, answer_format, separator):
    return parse_answer_key(answer, slots, answer_format, separator)[0]


def parse_answer_key(answer, slots, answer_format, separator):
    formats = ('letters', 'numbers', 'text') if answer_format == 'auto' else (answer_format,)
    candidates = {}
    for mode in formats:
        separators = ()
        if separator == ' ':
            parts = answer.split()
        elif separator == '\n':
            parts = answer.splitlines()
        elif separator is not None:
            parts = answer.split(separator)
        elif mode == 'text' and any(value == answer for _, value in slots):
            parts = [answer]
        else:
            pattern = r'([,;\r\n]+)' if mode == 'text' else r'([,;\s]+)'
            split = re.split(pattern, answer)
            parts = split[::2]
            used = set()
            for gap in split[1::2]:
                marks = {character for character in gap if character in ',;\r\n'}
                used.update(('\n' if character == '\r' else character) for character in marks or {' '})
            separators = tuple(mark for mark in (',', ';', '\n', ' ') if mark in used)
        tokens = [part.strip() for part in parts if part.strip()]
        keys = []
        for position, value in slots:
            if mode == 'letters':
                key = chr(ord('A') + position)
            elif mode == 'numbers':
                key = str(position + 1)
            else:
                key = value
            keys.append(key)
        if mode == 'letters':
            tokens = [token.upper() for token in tokens]
        elif mode == 'numbers':
            if not all(token.isdecimal() for token in tokens):
                continue
            tokens = [
                ''.join(str(decimal(digit)) for digit in token).lstrip('0') or '0'
                for token in tokens
            ]
        if tokens and all(keys.count(token) == 1 for token in tokens):
            indices = tuple(sorted({keys.index(token) for token in tokens}))
            if separator is not None and len(tokens) > 1:
                separators = (separator,)
            candidates.setdefault(indices, (mode, separators))

    if len(candidates) == 1:
        indices, (mode, separators) = next(iter(candidates.items()))
        return indices, mode, separators
    if candidates:
        raise ValueError('This key matches different options. Choose a key format explicitly.')
    raise ValueError('The key does not match the selected option fields.')

def required_correct(total, mark, unit='percent'):
    if unit == 'percent' and 0 <= mark <= 100:
        return (mark * total + 99) // 100
    if unit == 'answers' and 0 <= mark <= total:
        return mark
    raise ValueError('Invalid pass mark')



def short_text(html):
    """Conservatively support short textual answers, not media or structured content."""
    if re.search(r'\[sound:|<\s*(?:img|audio|video|svg|math|table|ol|ul|br|hr|pre|script|style|iframe|object|embed|mjx-container)\b', html, re.I):
        return ''
    html = re.sub(r'</\s*(?:div|p)\s*>', '\n', html, flags=re.I)
    text = unicode_normalize('NFC', unescape(re.sub(r'<[^>]*>', '', html))).strip()
    return text if 1 <= len(text) <= 100 and not any(c in text for c in '\r\n') else ''


def text_key(text):
    return ' '.join(text.casefold().split())


def answer_shape(text):
    """Use conservative surface categories; never infer a semantic answer type."""
    if re.fullmatch(r'[+-]?\d+(?:[.,]\d+)?\s*%', text):
        return 'percentage'
    if re.fullmatch(r'[£$€¥]\s*[+-]?[\d.,]+', text):
        return 'currency', text[0]
    if re.fullmatch(r'\d{1,4}[-/]\d{1,2}[-/]\d{1,4}', text):
        return 'date'
    if re.fullmatch(r'[+-]?[\d.,]+', text):
        return 'year' if re.fullmatch(r'(?:1\d{3}|20\d{2}|2100)', text) else 'number'
    if text_key(text) in {'true', 'false', 'yes', 'no', 'verdadero', 'falso', 'sí', 'si'}:
        return 'binary'
    if re.fullmatch(r'[A-Z]{2,8}', text):
        return 'acronym'
    if not any(c.isalpha() for c in text):
        return 'other'
    return 'short' if len(text.split()) <= 4 else 'long'


def answer_key(text):
    # Ignore cosmetic differences, while preserving meaningful accents and symbols.
    key = text_key(unicode_normalize('NFKC', text)).rstrip('.!?;:').lstrip('!?;:')
    if re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)', key):
        try:
            value = format(Decimal(key), 'f')
            return value.rstrip('0').rstrip('.') if '.' in value else value
        except InvalidOperation:
            pass
    return key


def words(html):
    text = unescape(re.sub(r'<[^>]*>', ' ', html))
    return re.findall(r'[^\W_]+', text.casefold(), flags=re.UNICODE)[:80]


def features(question, answer):
    tokens = words(question.prompt)
    return frozenset(
        ([('deck', question.deck_id)] if question.deck_id is not None else [])
        + [('tag', tag.casefold()) for tag in question.tags if tag]
        + [('word', word) for word in tokens if len(word) >= 3]
        + [('phrase', a, b) for a, b in zip(tokens, tokens[1:])]
        + [('answer_word', word) for word in words(answer) if len(word) >= 3]
    )


def numerical_value(answer):
    if not re.fullmatch(r'[+-]?\d+(?:\.\d+)?', answer):
        return None
    try:
        return float(answer)
    except ValueError:
        return None


class ChoiceBank:
    """Indexed, local distractor ranking with bounded candidate searches."""

    def __init__(self, bank):
        self.pools = defaultdict(list)
        self.postings = defaultdict(list)
        self.prompt_answers = defaultdict(set)
        for question in bank:
            prompt = text_key(short_text(question.prompt) or question.prompt)
            self.prompt_answers[prompt].update(answer_key(short_text(value)) for value in question.answers)
            if question.options or len(question.answers) != 1:
                continue
            value = short_text(question.answers[0])
            if not value:
                continue
            shape = answer_shape(value)
            if shape in ('binary', 'other'):
                continue
            group = (question.note_type_id, shape)
            keys = features(question, value)
            index = len(self.pools[group])
            self.pools[group].append((answer_key(value), question.answers[0], keys, value))
            for feature in keys:
                self.postings[group, feature].append(index)

    def generate(self, question):
        if question.options or len(question.answers) != 1:
            return question
        answer = short_text(question.answers[0])
        if not answer:
            return question
        prompt = text_key(short_text(question.prompt) or question.prompt)
        excluded = self.prompt_answers.get(prompt, set()) | {answer_key(answer)}
        group = (question.note_type_id, answer_shape(answer))
        pool = self.pools.get(group, ())
        if len(pool) < 4:
            return question

        keys = features(question, answer)
        # Include similar prompts, same-deck notes and matching tags even in huge
        # banks, rather than hoping they turn up in a random sample.
        candidates = set(random.sample(range(len(pool)), min(48, len(pool))))
        weights = {'deck': 3, 'tag': 5, 'word': 2, 'phrase': 3, 'answer_word': 1}
        feature_weights = {}
        for feature in keys:
            matches = self.postings.get((group, feature), ())
            if not matches:
                continue
            # Ubiquitous words or tags should contribute relatively little.
            feature_weights[feature] = weights[feature[0]] * (1 + log1p(len(pool) / len(matches)))
            candidates.update(random.sample(matches, min(32, len(matches))))

        number = numerical_value(answer)
        def score(index):
            _, _, candidate_keys, value = pool[index]
            shared = sum(feature_weights[feature] for feature in keys & candidate_keys if feature in feature_weights)
            # Prefer similarly sized alternatives and, for plain numbers, nearby values.
            length = 1 - abs(len(answer) - len(value)) / max(len(answer), len(value))
            other = numerical_value(value)
            proximity = 0 if number is None or other is None else 2 / (1 + log1p(abs(number - other)))
            return shared + length + proximity, random.random()

        selected = []
        seen = set(excluded)
        def take(indices):
            for index in indices:
                key, html, _, _ = pool[index]
                if key and key not in seen:
                    seen.add(key)
                    selected.append(html)
                    if len(selected) == 3:
                        break

        take(sorted(candidates, key=score, reverse=True))
        if len(selected) < 3:
            # Only scan the complete pool in the rare case where most sampled
            # answers are duplicates or alternative answers to the same prompt.
            take(sorted((i for i, entry in enumerate(pool) if entry[0] not in seen),
                        key=score, reverse=True))
        if len(selected) < 3:
            return question
        options = [question.answers[0], *selected]
        random.shuffle(options)
        return replace(question, options=tuple(options), correct_indices=(options.index(question.answers[0]),), generated=True)


def generated_choices(question, bank):
    """Use distinct, similar-shaped answers from other notes of the same type."""
    return ChoiceBank(bank).generate(question)


def hint_order(question, indices, kind):
    return sorted(indices, key=lambda i: sha256(f'{question.card_id}:{kind}:{i}'.encode()).digest())


def hint_state(question, level, *, recall=False):
    """Return visible hint, eliminated indices and whether another step is available.
    Keep at least one incorrect option or one hidden character.
    """
    custom = bool(question.hint.strip())
    step = max(0, level - int(custom))
    show_custom = custom and level > 0
    if question.options and not recall:
        wrong = hint_order(question, set(range(len(question.options))) - set(question.correct_indices), 'options')
        limit = max(0, len(wrong) - 1) if question.correct_indices else 0
        removed = min(limit, step * 2)
        return show_custom, '', tuple(wrong[:removed]), (custom and level == 0) or removed < limit
    answer = short_text(question.answers[0]) if len(question.answers) == 1 else ''
    letters = [i for i, char in enumerate(answer) if char.isalnum()]
    order = hint_order(question, letters, 'letters')
    limit = max(0, len(order) - 1)
    if not limit:
        return show_custom, '', (), custom and level == 0
    # First automatic hint shows the shape; later presses reveal letters progressively.
    revealed = min(limit, max(0, step - 1) * max(1, len(order) // 6))
    visible = set(order[:revealed])
    mask = ''.join(char if i not in letters or i in visible else '_' for i, char in enumerate(answer))
    return show_custom, mask if step else '', (), (custom and level == 0) or step == 0 or revealed < limit


class Session:
    def __init__(self, questions, count, pass_mark=75, random_order=True, recall=False, shuffle_options=False, *, pass_mark_unit='percent', open_mode='auto', allow_hints=False):
        self.questions = list(questions)
        if not 1 <= count <= len(self.questions):
            raise ValueError('Invalid exam settings')
        self.required_correct = required_correct(count, pass_mark, pass_mark_unit)
        if random_order:
            random.shuffle(self.questions)
        bank = self.questions
        self.questions = self.questions[:count]
        if open_mode == 'generated' and not recall:
            choice_bank = ChoiceBank(bank)
            self.questions = [choice_bank.generate(q) for q in self.questions]
        if shuffle_options and not recall:
            self.questions = [self._shuffle_options(q) for q in self.questions]
        self.pass_mark = pass_mark
        self.pass_mark_unit = pass_mark_unit
        self.recall = recall
        self.responses = {}
        self.open_mode = open_mode
        self.allow_hints = allow_hints
        self.hint_levels = {}

    @staticmethod
    def _shuffle_options(question):
        if not question.options:
            return question
        order = list(range(len(question.options)))
        random.shuffle(order)
        correct = set(question.correct_indices)
        return replace(question,
                       options=tuple(question.options[i] for i in order),
                       correct_indices=tuple(j for j, i in enumerate(order) if i in correct))

    def grade(self, index, response):
        q = self.questions[index]
        if self.recall or not q.options:
            if type(response) is not bool:
                raise ValueError('Expected self-assessment')
            return response
        return set(response) == set(q.correct_indices)

    def hints(self, index):
        return hint_state(self.questions[index], self.hint_levels.get(index, 0), recall=self.recall)

    def request_hint(self, index):
        if not self.allow_hints or not self.hints(index)[3]:
            return False
        self.hint_levels[index] = self.hint_levels.get(index, 0) + 1
        return True

    def hint_summary(self):
        return dict(hints_used=sum(self.hint_levels.values()), hinted_questions=len(self.hint_levels),
                    correct_with_hints=sum(i in self.hint_levels and self.grade(i, r) for i, r in self.responses.items()))

    def results(self):
        correct = sum(self.grade(i, r) for i, r in self.responses.items())
        total = len(self.questions)
        score = 100 * correct / total
        return dict(correct=correct, incorrect=len(self.responses)-correct, unanswered=total-len(self.responses), score=score, passed=correct >= self.required_correct)
