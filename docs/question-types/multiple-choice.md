# Multiple-choice questions

Assessment Mode supports single-answer and multiple-answer questions with up to ten options.

- **Single answer:** select one choice.
- **Multiple answers:** select every correct option. The whole selection must match the correct answer set.
- **True/False and Yes/No:** recognized binary pairs use affirmative and negative symbols. Generic two-choice questions do not reveal which answer is correct.

![Multiple-answer feedback](../release/screenshots/02-practice-feedback.png)

## Example field structure

Assessment Mode does not require a specific note type or another add-on. The following table shows one example of fields for a multiple-choice question:

| Field | Example |
| --- | --- |
| Question | Which two are Crown Dependencies? |
| Option A | Isle of Man |
| Option B | Isle of Wight |
| Option C | Jersey |
| Option D | Anglesey |
| Correct answers | A,C |
| Explanation (optional) | The Isle of Man and Jersey are Crown Dependencies. |
| Source (optional) | Your reference |

Field names are not mandatory. If your existing notes use a different structure, use [field mapping](field-mapping.md) to identify the question, options and answer key.

## Shuffle and recall

**Shuffle answer options** works independently of question order. Shuffled options retain their order while navigating the exam. The progress bar tracks question position; the footer tracks answers completed. Questions with exactly two options and one correct answer use a side-by-side layout. Recognized True/False and Yes/No pairs in several languages use affirmative and negative symbols; generic binary questions retain normal answer indicators. Symbols do not reveal correctness.

Choice questions are graded by exact match of the selected option set. **Recall only** treats every question as open in either mode.

To turn simple Q&A notes into choices temporarily, see [Generated multiple choice](generated-multiple-choice.md).
