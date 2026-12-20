# Presets and settings

Save a reusable assessment configuration for a particular exam or study routine. Presets are separate from the selected deck and Practice/Exam mode.

## Save and manage presets

- Open **Tools → Assessment Mode → Manage presets…** to create, inspect, edit, rename, duplicate or delete presets. Presets contain exam rules, not the Practice/Exam mode.
- **Save preset…** remains in Assessment setup as a shortcut to save the current rules; preset deletion and other management actions are in the dedicated manager.

## Global preferences

- Open **Tools → Assessment Mode → Settings…** to change the accent color, default mode or default rules. Remembered deck rules take precedence if enabled. Select a saved preset manually or choose **No preset** in Assessment setup. Turning off remembering deck settings retains previous snapshots but stops applying or updating them; existing and resumed sessions retain their own settings.

Use **Save preset…** in **Assessment setup** to save the current exam rules under a name. Select that preset with any deck selection and either mode; Practice/Exam is independent of the preset. Set the **Pass mark** as a percentage or a number of correct answers; the equivalent is shown as you configure the session. A percentage is applied to the actual number of questions. Choose an **Accent color** for the whole add-on in Settings. Presets, last-used deck settings and global preferences are saved per profile in `exam-mode-settings.json`.

## Shortcuts and export

Settings also lists the existing keyboard shortcuts (read-only) and offers separate JSON exports for completed history, presets and exclusions. These exports do not include the Anki collection, media or unfinished sessions. Import and shortcut customization are not currently supported.

See [data and privacy](../reference/data-storage.md) for storage locations.
