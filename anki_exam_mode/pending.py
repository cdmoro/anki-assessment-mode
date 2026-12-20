"""Resumable, profile-local assessment snapshots (one per deck and mode)."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from uuid import uuid4

from .engine import Question, Session
from .history import HistoryStore


def now():
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PendingSession:
    token: str
    deck_id: int
    mode: str
    rules: dict
    questions: list
    updated_at: str
    state: dict

    @classmethod
    def new(cls, deck_id, mode, rules, session):
        actual = {**rules, 'mode': mode, 'mark': session.pass_mark,
                  'mark_unit': session.pass_mark_unit, 'recall': session.recall,
                  'open_mode': session.open_mode, 'allow_hints': session.allow_hints}
        return cls(uuid4().hex, deck_id, mode, actual,
                   [asdict(question) for question in session.questions], now(), {})

    def restore(self):
        questions = []
        for fields in self.questions:
            fields = dict(fields)
            for key in ('answers', 'options', 'correct_indices', 'key_separators'):
                fields[key] = tuple(fields[key])
            fields['tags'] = tuple(fields.get('tags', ()))
            questions.append(Question(**fields))
        session = Session(questions, len(questions), self.rules['mark'], random_order=False,
                          recall=self.rules['recall'], pass_mark_unit=self.rules['mark_unit'])
        session.open_mode = self.rules.get('open_mode', 'auto')
        session.allow_hints = self.rules.get('allow_hints', False)
        session.hint_levels = {int(i): level for i, level in self.state.get('hint_levels', {}).items()}
        session.responses = {
            int(index): value if isinstance(value, bool) else tuple(value)
            for index, value in self.state.get('responses', {}).items()
        }
        return session

    @property
    def answered(self):
        return len(set(self.state.get('responses', {})) | (set(self.state.get('open_responses', {})) if self.mode == 'exam' else set()))

    @property
    def has_progress(self):
        """Whether replacement would lose answers or meaningful interaction."""
        state = self.state
        return bool(
            self.answered or state.get('open_responses') or state.get('revealed')
            or state.get('reviewing') or state.get('review_grades')
            or state.get('open_draft', '').strip()
            or any(draft.strip() for draft in state.get('practice_drafts', {}).values())
            or any(state.get('choice_drafts', {}).values())
            or any(state.get('hint_levels', {}).values())
        )

    @property
    def total(self):
        return len(self.questions)

    @property
    def local_date(self):
        return datetime.fromisoformat(self.updated_at).astimezone()

    @property
    def remaining(self):
        minutes = self.rules.get('minutes', 0)
        return max(0, minutes * 60 - self.state.get('elapsed', 0)) if minutes else None


class PendingStore:
    def __init__(self, profile_directory):
        self.history = HistoryStore(profile_directory)

    def sessions(self, deck_id):
        with self.history._connect() as connection:
            rows = connection.execute('SELECT * FROM pending_sessions WHERE deck_id = ?', (deck_id,)).fetchall()
        return {row['mode']: PendingSession(
            row['token'], row['deck_id'], row['mode'], json.loads(row['rules']),
            json.loads(row['questions']), row['updated_at'], json.loads(row['state']),
        ) for row in rows}

    def begin(self, pending, state):
        """Replace only the selected deck/mode, atomically, once ready to start."""
        timestamp = now()
        with self.history._connect() as connection:
            connection.execute("""
                INSERT INTO pending_sessions (token, deck_id, mode, rules, questions, updated_at, state)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(deck_id, mode) DO UPDATE SET token=excluded.token,
                  rules=excluded.rules, questions=excluded.questions,
                  updated_at=excluded.updated_at, state=excluded.state
            """, (pending.token, pending.deck_id, pending.mode, json.dumps(pending.rules),
                  json.dumps(pending.questions, ensure_ascii=False), timestamp,
                  json.dumps(state, ensure_ascii=False)))
        pending.state, pending.updated_at = state, timestamp

    def save(self, pending, state):
        timestamp = now()
        with self.history._connect() as connection:
            cursor = connection.execute(
                'UPDATE pending_sessions SET state=?, updated_at=? WHERE token=?',
                (json.dumps(state, ensure_ascii=False), timestamp, pending.token),
            )
            if cursor.rowcount != 1:
                raise ValueError('The saved session no longer exists.')
        pending.state, pending.updated_at = state, timestamp

    def discard(self, token):
        with self.history._connect() as connection:
            connection.execute('DELETE FROM pending_sessions WHERE token=?', (token,))
