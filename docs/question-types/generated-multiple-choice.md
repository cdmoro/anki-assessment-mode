# Generated multiple choice

The experimental **Generated multiple choice** setting converts suitable open Q&A questions into four-choice questions during an assessment. It does not create new notes or change your existing ones.

For example, a deck containing country-to-capital questions might supply other capital cities as alternative answers.

## How it works

The add-on looks for three distinct short alternative answers from the same note type within the selected question bank. It considers shared tags, subdecks, similarity of question wording, answer shape and length, and nearby numerical values.

If there are fewer than three suitable alternatives, the question falls back to Automatic (mental recall in Practice, optional typing in Exam). Recall only takes precedence over generation.

::: warning Experimental
Generated distractors can be unrelated, ambiguous or also correct. The feature works best with **homogeneous decks** containing similar questions and answers. Inspect generated choices before relying on them for a formal exam.
:::

## Example

| Question | Reference answer |
| --- | --- |
| What is the capital of France? | Paris |
| What is the capital of Italy? | Rome |
| What is the capital of Germany? | Berlin |
| What is the capital of Austria? | Vienna |

These answers provide a natural pool of alternatives for a generated four-choice question. A deck mixing capitals, dates, definitions and long explanations is less likely to produce useful alternatives.

To disable generated choices, select Automatic, Type answer or Free recall in [Assessment setup](../guide/assessment-settings.md).
