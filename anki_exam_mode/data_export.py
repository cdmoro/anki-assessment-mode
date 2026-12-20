"""Read-only JSON exports of profile-local Assessment Mode data."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .exclusions import ExclusionStore
from .history import HistoryStore
from .settings import ExamSettings


def export_payload(profile_directory, kind):
    if kind == 'history':
        history = HistoryStore(profile_directory)
        attempts = [attempt for deck_id in history.decks() for attempt in history.attempts(deck_id)]
        data = [asdict(attempt) for attempt in sorted(attempts, key=lambda a: (a.completed_at, a.id))]
    elif kind == 'presets':
        settings = ExamSettings(profile_directory)
        data = {'presets': settings.presets}
    elif kind == 'exclusions':
        data = [asdict(record) for record in ExclusionStore(profile_directory).records()]
    else:
        raise ValueError('Unknown export type.')
    return {'format_version': 1, 'type': kind, 'exported_at': datetime.now(timezone.utc).isoformat(), 'data': data}


def write_export(profile_directory, kind, destination):
    destination = Path(destination)
    payload = export_payload(profile_directory, kind)
    temporary_path = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
