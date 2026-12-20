"""Place the assessment action below Anki's existing Study Now button."""

import re


COMMAND = 'anki-exam-mode:setup'  # Keep the existing bridge command stable.
LABEL = 'Assessment…'
BUTTON_ID = 'anki-assessment-start'

# The id is stable across languages, unlike the localized Study Now label.
STUDY_BUTTON = re.compile(
    r'<button\b[^>]*\s+id\s*=\s*(?:"study"|\'study\'|study(?=\s|>))[^>]*>.*?</button\s*>',
    re.IGNORECASE | re.DOTALL,
)


def insert_button(table, button_html):
    """Return the modified table and whether the action is in its study cell."""
    if f'id="{BUTTON_ID}"' in table:
        return table, True
    match = STUDY_BUTTON.search(table)
    if match is None:
        return table, False
    # Use a normal, non-autofocused Anki button in a separate block. Study Now
    # retains its primary styling, shortcut, and original autofocus behavior.
    block = f'<div style="margin-top: 8px; white-space: nowrap;">{button_html}</div>'
    return table[:match.end()] + block + table[match.end():], True
