"""Profile-local completed-attempt history, independent of the Anki collection."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .settings import normalize_rules


HISTORY_FILENAME = 'exam-mode-history.sqlite3'


@dataclass(frozen=True)
class Attempt:
    id: int
    deck_id: int
    deck_name: str
    mode: str
    completed_at: str
    total: int
    correct: int
    incorrect: int
    unanswered: int
    pass_mark: int
    pass_mark_unit: str
    required_correct: int
    elapsed: int
    rules: dict

    @property
    def score(self):
        return 100 * self.correct / self.total

    @property
    def passed(self):
        return self.correct >= self.required_correct

    @property
    def pass_percentage(self):
        return self.pass_mark if self.pass_mark_unit == 'percent' else 100 * self.pass_mark / self.total

    @property
    def pass_label(self):
        return f'{self.pass_mark}%' if self.pass_mark_unit == 'percent' else f'{self.pass_mark}/{self.total}'

    @property
    def local_date(self):
        return datetime.fromisoformat(self.completed_at).astimezone()

    def retry_rules(self):
        """Restore the original setup, not current presets or deck settings."""
        return normalize_rules({
            'count': self.total, **self.rules,
            'mark': self.pass_mark, 'mark_unit': self.pass_mark_unit,
        })


@dataclass(frozen=True)
class HistoryDeck:
    name: str
    deck_ids: frozenset
    count: int


def history_deck_scopes(current, historical, counts):
    """Build non-empty history filters for decks and their existing ancestors.

    Live decks follow their current path; removed decks remain selectable and
    use their last recorded path to find surviving ancestors.
    """
    current_by_name = {name.casefold(): key for key, name in current.items()}
    scopes = {}
    for key, count in counts.items():
        if not count:
            continue
        name = current.get(key, historical[key])
        scopes.setdefault(key, set()).add(key)
        parts = name.split('::')
        for length in range(1, len(parts)):
            parent = current_by_name.get('::'.join(parts[:length]).casefold())
            if parent is not None:
                scopes.setdefault(parent, set()).add(key)
    return {
        key: HistoryDeck(
            current[key] if key in current else f'{historical[key]} (deleted)',
            frozenset(members), sum(counts[member] for member in members),
        )
        for key, members in scopes.items()
    }


class HistoryStore:
    def __init__(self, profile_directory):
        self.path = Path(profile_directory) / HISTORY_FILENAME

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS attempts (
                        id INTEGER PRIMARY KEY,
                        deck_id INTEGER NOT NULL,
                        deck_name TEXT NOT NULL,
                        mode TEXT NOT NULL CHECK (mode IN ('practice', 'exam')),
                        completed_at TEXT NOT NULL,
                        total INTEGER NOT NULL CHECK (total > 0),
                        correct INTEGER NOT NULL CHECK (correct >= 0),
                        incorrect INTEGER NOT NULL CHECK (incorrect >= 0),
                        unanswered INTEGER NOT NULL CHECK (unanswered >= 0),
                        pass_mark INTEGER NOT NULL CHECK (pass_mark >= 0),
                        pass_mark_unit TEXT NOT NULL CHECK (pass_mark_unit IN ('percent', 'answers')),
                        required_correct INTEGER NOT NULL CHECK (required_correct BETWEEN 0 AND total),
                        elapsed INTEGER NOT NULL CHECK (elapsed >= 0),
                        rules TEXT NOT NULL,
                        CHECK (correct + incorrect + unanswered = total)
                    )
                """)
                connection.execute("""
                    CREATE INDEX IF NOT EXISTS attempts_deck_mode_date
                    ON attempts (deck_id, mode, completed_at, id)
                """)
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS pending_sessions (
                        token TEXT NOT NULL UNIQUE,
                        deck_id INTEGER NOT NULL,
                        mode TEXT NOT NULL CHECK (mode IN ('practice', 'exam')),
                        rules TEXT NOT NULL,
                        questions TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        state TEXT NOT NULL,
                        PRIMARY KEY (deck_id, mode)
                    )
                """)
                yield connection
        finally:
            connection.close()

    def record(self, deck_id, deck_name, mode, session, elapsed, rules, *, completed_at=None, pending_token=None):
        """Append a finalized attempt once, storing a snapshot of the setup."""
        completed_at = completed_at or datetime.now(timezone.utc)
        if completed_at.tzinfo is None:
            raise ValueError('Attempt time must include a time zone.')
        results = session.results()
        actual_rules = {
            **rules, 'mode': mode,
            'mark': session.pass_mark, 'mark_unit': session.pass_mark_unit,
            'recall': session.recall,
            'hint_usage': session.hint_summary(),
        }
        with self._connect() as connection:
            cursor = connection.execute("""
                INSERT INTO attempts (
                    deck_id, deck_name, mode, completed_at, total,
                    correct, incorrect, unanswered, pass_mark, pass_mark_unit,
                    required_correct, elapsed, rules
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                deck_id, deck_name, mode, completed_at.astimezone(timezone.utc).isoformat(),
                len(session.questions), results['correct'], results['incorrect'], results['unanswered'],
                session.pass_mark, session.pass_mark_unit, session.required_correct, elapsed,
                json.dumps(actual_rules, ensure_ascii=False),
            ))
            if pending_token is not None:
                deleted = connection.execute('DELETE FROM pending_sessions WHERE token=?', (pending_token,))
                if deleted.rowcount != 1:
                    raise ValueError('The pending session has already been replaced or completed.')
            return cursor.lastrowid

    def attempts(self, deck_id, mode=None):
        return self.attempts_for_decks((deck_id,), mode)

    def attempts_for_decks(self, deck_ids, mode=None):
        """Read the combined history of a scope in chronological order."""
        args = list(set(deck_ids))
        if not args:
            return []
        placeholders = ', '.join('?' for _ in args)
        query = f'SELECT * FROM attempts WHERE deck_id IN ({placeholders})'
        if mode is not None:
            query += ' AND mode = ?'
            args.append(mode)
        query += ' ORDER BY completed_at, id'
        with self._connect() as connection:
            rows = connection.execute(query, args).fetchall()
        return self._decode_attempts(rows)

    def attempt(self, attempt_id):
        with self._connect() as connection:
            rows = connection.execute('SELECT * FROM attempts WHERE id = ?', (attempt_id,)).fetchall()
        return next(iter(self._decode_attempts(rows)), None)

    def recent_attempts(self, limit=5):
        """Latest completed assessments across decks and modes, newest first."""
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT * FROM attempts ORDER BY completed_at DESC, id DESC LIMIT ?
            """, (max(0, limit),)).fetchall()
        return self._decode_attempts(rows)

    @staticmethod
    def _decode_attempts(rows):
        result = []
        for row in rows:
            values = dict(row)
            values['rules'] = json.loads(values['rules'])
            result.append(Attempt(**values))
        return result

    def deck_counts(self):
        """Total completed attempts per historical deck, across both modes."""
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT deck_id, COUNT(*) AS total FROM attempts GROUP BY deck_id
            """).fetchall()
        return {row['deck_id']: row['total'] for row in rows}

    def deck_mode_counts(self):
        """Completed attempt counts grouped by original deck and mode."""
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT deck_id, mode, COUNT(*) AS total FROM attempts GROUP BY deck_id, mode
            """).fetchall()
        counts = {}
        for row in rows:
            counts.setdefault(row['deck_id'], {})[row['mode']] = row['total']
        return counts

    def decks(self):
        """Historical names, newest record first, including removed/renamed decks."""
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT deck_id, deck_name FROM attempts
                WHERE id IN (SELECT MAX(id) FROM attempts GROUP BY deck_id)
                ORDER BY id DESC
            """).fetchall()
        return {row['deck_id']: row['deck_name'] for row in rows}
