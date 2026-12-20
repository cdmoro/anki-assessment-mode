# Getting started

Assessment Mode for Anki lets you use the notes you already have as a question bank for independent assessments. It complements spaced repetition; it does not replace Anki's normal reviews or modify your FSRS scheduling.

## Installation

The add-on requires **Anki Desktop**. It does not run in AnkiMobile, AnkiDroid or the AnkiWeb reviewer.

Once you have the add-on's AnkiWeb code, go to **Tools → Add-ons → Get Add-ons**, enter the code and restart Anki. Alternatively, if you have the packaged `.ankiaddon` file, open it with Anki, then restart. See [Development](../development.md) to build the package from source.

## Your first assessment

1. Open a deck and click **Assessment…** beneath **Study Now**. Alternatively, select **Tools → Assessment Mode → Start assessment…** and choose a deck.
2. Select **Practice** or **Exam**.
3. Set the question count, pass mark and optional time limit.
4. Start the assessment. If an unfamiliar note type needs mapping, [map its fields](../question-types/field-mapping.md) to continue.
5. At the end, review your score and mistakes.

![Assessment setup](../release/screenshots/01-setup.png)

If the study button is unavailable (for example, after completing your daily reviews), the Assessment action is available in the bottom bar.

## Practice or Exam?

| | Practice | Exam |
| --- | --- | --- |
| Navigation | Freely move between questions | Answer sequentially; no going back |
| Feedback | Immediately after verification or reveal | After submission |
| Hints | Enabled by default | Disabled by default |
| Edit notes | Available | Not available |
| Time limit | Optional | Optional |
| Open answers | Recall or type, then self-grade | Recall or type, then self-grade after submission |

Use Practice to learn and correct gaps. Use Exam to test how much you can recall under conditions that are closer to a real assessment.

Start with a small set of questions, or create a [mock exam from a parent deck](assessment-settings.md).
