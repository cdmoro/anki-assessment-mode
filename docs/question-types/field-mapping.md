# Field mapping

Assessment Mode reads note fields rather than executing Anki card templates. It is independent of note-type names and the add-on that created them. A field mapping tells it where to find the information needed for each question, and is saved per note type.

## Automatic mapping

Familiar field structures are mapped automatically, including Q&A notes with Front and Back fields and choice questions with Question, Option A/Option B/etc. and a Correct answers field containing letter keys. These are field conventions, not required note types. For other structures, Assessment Mode suggests fields (including case-insensitive names and indexed options such as Option A, Option_1, or Choice-2) for confirmation. Unknown or ambiguous fields remain unselected.

Use **Review field mapping…** in the setup dialog to edit a selected note type’s mapping. Mappings are saved by note-type ID in `exam-mode-field-mappings.json` in the active profile directory, alongside the collection database.

## Map a custom note type

Open **Review field mapping…** in Assessment setup or follow the prompt when starting an assessment with an unmapped note type.

In the mapping dialog, first choose **Question and answer (Q&A)** or **Multiple choice**. For Q&A, select a question field and an answer field. For multiple choice, select the question, the correct answer key, and the fields that contain each option. Leave a slot unused to preserve a gap in letter or number keys.

Optional fields include Explanation, Source and Hint.

For Q&A notes, map a question field (for example, Front or Prompt) and a reference answer field (Back or Answer). For choice notes, map the question, answer key and each available option field.

## Answer-key formats

Below **Correct answer key**, the dialog shows the detected format and separator. The sample preview shows the stored key and the extracted options. **Auto-detect** accepts letters, numbers, and exact option text. The **Answer format** and **Answer separator** controls default to Auto-detect; select a different value only if automatic detection does not match the stored answers.

| Stored key | Meaning |
| --- | --- |
| A | First option |
| A,C | First and third options |
| 1;3 | First and third options |
| Mars | Choice containing the exact text Mars |

The correct key must refer to an available option. If automatic detection is ambiguous, explicitly set the format and separator and check the sample preview before saving.

## Custom mapping example

For a note type with Prompt, First, Second, Third, Key, Rationale and Reference, select **Multiple choice**, map Prompt to Question, Key to the correct answer key, First/Second/Third to the corresponding option slots, Rationale to Explanation and Reference to Source.

See [compatibility and limitations](../reference/limitations.md) for unsupported template features.
