# Excluded questions

Exclude a note from future exams without deleting it or changing its Anki scheduling. You can still practise excluded notes.

## Exclude and restore

- In **Practice**, use **Exclude** next to Edit and Flag to keep a note out of future Exam sessions. The action changes to **Restore**, allowing you to undo it. It never changes the current session or Anki's scheduling.
- From the results screen, open **Review mistakes** (or **Review answers** for a perfect score), optionally select **Show all questions**, and exclude or restore individual questions. In Anki's Browser, right-click selected cards or notes and use **Assessment Mode → Exclude from exams** or **Restore to exams** to change multiple notes at once.
- Open **Tools → Assessment Mode → Excluded questions…** (or **Manage excluded questions…** in Assessment setup) to search, filter by deck and subdecks, or restore selected notes. You can also edit a note using the same lightweight field editor. The list retains exclusion dates and shows the last known question and deck for deleted notes.

## How exclusion works

- Exclusions are stored by note ID in `exam-mode-exclusions.sqlite3` in the active Anki profile. Moving a note to another deck does not restore it. Exclusions are local and do not sync or alter Anki's collection. The setup counts distinguish manually excluded notes, incompatible notes and note types that still need mapping.
- Only newly started Exam sessions (including **Try again**) omit excluded notes, before question sampling. Existing or resumed sessions retain their original questions and grading. Practice always includes otherwise compatible excluded notes.
