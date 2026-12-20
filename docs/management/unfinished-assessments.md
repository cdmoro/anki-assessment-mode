# Unfinished assessments

An unexpected interruption does not need to lose an assessment. Practice and Exam save their progress locally.

## Save and resume

- Practice and Exam automatically save their progress in the current profile. Each selected deck ID has at most one unfinished Practice session and one unfinished Exam session; the original questions, shuffled order, confirmed answers, drafts, position, revealed answers and settings are retained.
- Select a deck in **Assessment setup** to see its unfinished sessions, answered counts, last activity and remaining time. **Resume practice** or **Resume exam** restores the saved session independently of the current setup controls. **Start new** requests confirmation before replacing a pending session of that same mode that contains answers, drafts, revealed answers or other meaningful progress; the old session is replaced only after the new exam is prepared successfully.
- Close the assessment window and select **Save & exit**, **Discard progress**, or **Cancel**. When finishing an incomplete assessment (if Require all answers is off), you can also finish anyway, leaving unanswered questions worth zero points. The timer pauses while the session is saved. Progress is saved on each answer, navigation change and typed draft, plus a checkpoint every five seconds for elapsed time. An unexpected shutdown may lose up to a checkpoint interval of elapsed time.

## Grading and storage

- If open answers have been submitted but not fully graded, closing the grading window saves the grades already given. Resume returns directly to grading instead of allowing more answers. Only a completed submission appears in history; finalizing the attempt and removing the pending session are a single database transaction.
- Pending sessions share the profile-local database `exam-mode-history.sqlite3` with completed attempts, but are stored separately and are never included in history statistics. They do not sync through Anki. The original question HTML is preserved, but local media files are read from the current collection media folder.
