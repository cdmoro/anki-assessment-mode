# Data and privacy

Assessment Mode stores its settings and performance data locally in the active Anki profile, separately from Anki's collection.

| File | Contents |
| --- | --- |
| `exam-mode-settings.json` | Global preferences, presets and remembered deck settings. |
| `exam-mode-field-mappings.json` | Note type field mappings. |
| `exam-mode-history.sqlite3` | Completed attempts and unfinished sessions. |
| `exam-mode-exclusions.sqlite3` | Excluded note IDs and last-known details. |

These files are not synced by AnkiWeb. Different Anki profiles have separate settings and results. Include these files in your own backups if you want to preserve assessment data.

## Collection changes

Assessment grading does not change scheduling, FSRS or review history. Explicitly editing notes or setting flags changes the original Anki collection. Exclusion affects only Assessment Mode, not the original deck.

## Export

Under **Tools → Assessment Mode → Settings…**, export history, presets or exclusions separately as JSON. Exports do not include unfinished sessions, media or the collection. Import is not currently supported.
