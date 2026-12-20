"""Profile-local, reversible note exclusions; never touches Anki scheduling."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class Exclusion:
    note_id: int
    prompt: str
    deck_name: str
    excluded_at: str


class ExclusionStore:
    def __init__(self, profile_directory):
        self.path = Path(profile_directory) / 'exam-mode-exclusions.sqlite3'

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS exclusions (
                        note_id INTEGER PRIMARY KEY,
                        prompt TEXT NOT NULL,
                        deck_name TEXT NOT NULL,
                        excluded_at TEXT NOT NULL
                    )
                """)
                yield connection
        finally:
            connection.close()

    def records(self):
        with self._connect() as connection:
            rows = connection.execute(
                'SELECT note_id, prompt, deck_name, excluded_at FROM exclusions ORDER BY excluded_at DESC, note_id'
            ).fetchall()
        return [Exclusion(*row) for row in rows]

    def ids(self):
        with self._connect() as connection:
            return {row[0] for row in connection.execute('SELECT note_id FROM exclusions')}

    def exclude(self, notes):
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.executemany(
                'INSERT OR IGNORE INTO exclusions VALUES (?, ?, ?, ?)',
                [(note_id, prompt, deck_name, timestamp) for note_id, prompt, deck_name in notes],
            )

    def restore(self, note_ids):
        with self._connect() as connection:
            connection.executemany('DELETE FROM exclusions WHERE note_id=?', [(note_id,) for note_id in note_ids])
