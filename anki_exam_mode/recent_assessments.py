"""Shared recent-attempt presentation and Anki deck-list HTML rendering."""

from dataclasses import dataclass
from html import escape

MODE_LABELS = {'practice': 'Practice', 'exam': 'Exam'}
RECENT_LIMIT = 5
SECTION_ID = 'anki-assessment-recent'
HISTORY_COMMAND = 'anki-exam-mode:history'
NEW_COMMAND = 'anki-exam-mode:new'
RETRY_PREFIX = 'anki-exam-mode:retry:'

# Match the native history cards in both themes.
RESULT_COLORS = {True: ('#157347', '#4ad180'), False: ('#b02932', '#ff817d')}
MUTED_COLORS = ('#526078', '#b9c0ca')


@dataclass(frozen=True)
class AttemptCard:
    name: str
    mode: str
    score: str
    result: str
    date: str
    description: str


def attempt_card(attempt, deck_name):
    mode = MODE_LABELS[attempt.mode]
    score = f'{attempt.score:.1f}%'
    result = 'Passed' if attempt.passed else 'Not passed'
    return AttemptCard(
        deck_name, mode, score, result, attempt.local_date.strftime('%d %b, %H:%M'),
        f'{deck_name}\n{mode} · {score} · {result}\n{attempt.local_date:%d %b %Y, %H:%M}',
    )


def render_recent_assessments(attempts, current_decks):
    """Render a responsive row of cards without altering the deck tree."""
    cards = []
    for attempt in attempts[:RECENT_LIMIT]:
        exists = attempt.deck_id in current_decks
        name = current_decks.get(attempt.deck_id, f'{attempt.deck_name} (deleted)')
        card = attempt_card(attempt, name)
        full_name = escape(card.name, quote=True)
        short_name = escape(card.name.split('::')[-1])
        if exists:
            retry = (f'<button type="button" onclick="pycmd(\'{RETRY_PREFIX}{attempt.id}\')" '
                     f'aria-label="Try again: {full_name}">Try again</button>')
        else:
            retry = '<button type="button" disabled title="This deck no longer exists">Try again</button>'
        cards.append(f'''
            <article class="assessment-recent-card" title="{escape(card.description, quote=True)}">
                <div class="assessment-recent-name" title="{full_name}">{short_name}</div>
                <div class="assessment-recent-mode">{card.mode}</div>
                <div class="assessment-recent-score">{card.score}</div>
                <div class="assessment-recent-result {'passed' if attempt.passed else 'failed'}">{card.result}</div>
                <div class="assessment-recent-date">{card.date}</div>
                {retry}
            </article>''')
    body = ('<div class="assessment-recent-strip">' + ''.join(cards) + '</div>' if cards
            else '<div class="assessment-recent-mode">No completed assessments yet.</div>')
    return f'''
<style>
#{SECTION_ID} {{
    --assessment-surface: #ffffff; --assessment-border: #d5dce6;
    --assessment-action: #255bc7;
    --assessment-text: #172235; --assessment-muted: {MUTED_COLORS[0]};
    --assessment-passed: {RESULT_COLORS[True][0]}; --assessment-failed: {RESULT_COLORS[False][0]};
    max-width: 850px; width: 95%; box-sizing: border-box;
    margin: 28px auto 16px; text-align: start; color: var(--assessment-text);
}}
.night-mode #{SECTION_ID}, .nightMode #{SECTION_ID} {{
    --assessment-surface: #292c30; --assessment-border: #454b54;
    --assessment-action: #a4bfff;
    --assessment-text: #f4f5f7; --assessment-muted: {MUTED_COLORS[1]};
    --assessment-passed: {RESULT_COLORS[True][1]}; --assessment-failed: {RESULT_COLORS[False][1]};
}}
#{SECTION_ID} .assessment-recent-header {{
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    margin-bottom: 12px;
}}
#{SECTION_ID} h2 {{ margin: 0; font-size: 1.1em; font-weight: 600; }}
#{SECTION_ID} .assessment-recent-actions {{ display: flex; flex-wrap: wrap; gap: 6px; }}
#{SECTION_ID} .assessment-recent-strip {{
    display: flex; flex-wrap: wrap; gap: 8px;
}}
#{SECTION_ID} .assessment-recent-card {{
    background: var(--assessment-surface); border: 1px solid var(--assessment-border);
    border-radius: 8px; padding: 10px; box-sizing: border-box;
    flex: 1 1 calc((100% - 32px) / 5); max-width: 165px; min-width: 104px;
    display: flex; flex-direction: column; gap: 2px;
}}
#{SECTION_ID} .assessment-recent-name {{
    font-weight: 600; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}}
#{SECTION_ID} .assessment-recent-mode {{ color: var(--assessment-muted); font-size: 0.87em; }}
#{SECTION_ID} .assessment-recent-score {{ font-size: 22px; font-weight: 700; }}
#{SECTION_ID} .assessment-recent-result {{ font-size: 12px; font-weight: 600; }}
#{SECTION_ID} .passed {{ color: var(--assessment-passed); }}
#{SECTION_ID} .failed {{ color: var(--assessment-failed); }}
#{SECTION_ID} .assessment-recent-date {{ color: var(--assessment-muted); font-size: 11px; }}
/* Override Anki's native pill-button sizing only inside this section. */
#{SECTION_ID} button {{
    box-sizing: border-box; min-width: 0; max-width: 100%; margin: 0;
    padding: 5px 8px; font-size: 12px; line-height: 1.4;
    color: var(--assessment-action); background: transparent; box-shadow: none;
    border: 1px solid transparent; border-radius: 5px; white-space: nowrap;
    cursor: pointer;
}}
#{SECTION_ID} .assessment-recent-actions button {{
    border-color: var(--assessment-border);
}}
#{SECTION_ID} .assessment-recent-card button {{
    align-self: stretch; width: 100%;
    margin-top: 7px; border: 0; border-top: 1px solid var(--assessment-border);
    border-radius: 0 0 4px 4px; padding: 7px 0 1px;
    font-weight: 600;
}}
#{SECTION_ID} button:hover, #{SECTION_ID} button:focus-visible {{
    background: var(--assessment-border); box-shadow: none;
}}
#{SECTION_ID} button:focus-visible {{
    outline: 2px solid var(--assessment-action) !important; outline-offset: 1px;
}}
#{SECTION_ID} button:disabled, #{SECTION_ID} button:disabled:hover {{
    color: var(--assessment-muted); background: transparent; cursor: not-allowed;
    opacity: 0.65;
}}
</style>
<section id="{SECTION_ID}" aria-labelledby="{SECTION_ID}-title">
    <div class="assessment-recent-header">
        <h2 id="{SECTION_ID}-title">Recent assessments</h2>
        <div class="assessment-recent-actions">
            <button type="button" onclick="pycmd('{HISTORY_COMMAND}')">View history</button>
            <button type="button" onclick="pycmd('{NEW_COMMAND}')">New assessment</button>
        </div>
    </div>
    {body}
</section>'''
