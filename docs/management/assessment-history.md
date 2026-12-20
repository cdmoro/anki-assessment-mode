# Assessment history

Assessment history tracks independent assessment performance across decks and modes, without modifying Anki review history.

![Assessment history and score evolution](../release/screenshots/07-history.png)

## Browse results

- Open **Tools → Assessment Mode → Assessment history…** or click **View history** on the results screen.
- The five most recent completed assessments across all decks and modes appear at the top. Click a card to select its deck, mode, and exact attempt in the history table.
- Select a deck with completed assessments (the total number of attempts appears in parentheses) and filter by **Practice**, **Exam**, or **All modes**. Each mode shows its attempt count for the selected deck. Parent decks include their own attempts and those of all descendant decks, even when they have no direct attempts. The best and average score, attempt count, and chart reflect the selected filters; a **Deck** column identifies the original deck in aggregated views. The chart plots attempts in chronological order, with the pass mark as a dashed benchmark.
- Select a row to inspect the answer counts and the rules used for that attempt. Percentages are calculated using the actual number of questions, and the pass mark is shown using the original unit.

## Start or retry assessments from history

- Click **Start assessment…** in history to open setup for the selected deck (including subdecks), with the selected mode if filtered, or the normal remembered/default mode otherwise. The regular setup and saved-session safeguards still apply. Deleted decks cannot be used to start an assessment.
- Each fully graded submission, including time expiry and **Try again**, is recorded independently. Abandoned sessions or incomplete self-grading are not included.
- History is kept by the ID of the originally selected deck (including parent decks) in a separate profile-local SQLite database, `exam-mode-history.sqlite3`. Renamed and moved decks follow their current location; deleted decks can still be selected and are included under surviving parents matching their last recorded path. The database is local to the profile and is not part of Anki's collection sync; no scheduling data is changed.

## Recent assessments on Anki's home screen

![Recent assessments on Anki's deck list](../release/screenshots/08-home-recent-assessments.png)

The main deck list shows the five most recent completed assessments across decks and modes. **Try again** starts a new assessment directly with the original deck, mode and saved rules (sampling questions from the current bank). If an unfinished session of the same mode contains answers or other saved interaction, confirmation is required before replacing it. An empty session is replaced without prompting. **View history** and **New assessment** open the existing dialogs. Toggle **Show recent assessments on deck list** in Settings to hide the section.
