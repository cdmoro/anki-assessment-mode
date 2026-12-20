# [New add-on] Assessment Mode for Anki — turn your decks into practice tests and mock exams

Hi everyone!

I’ve been using Anki to prepare for the Life in the UK test, and I kept wishing I could take a mock exam using the questions I already had in my decks.

Anki is great for spaced repetition, but sometimes I just want to know how prepared I actually am: give me 24 random questions, set a time limit and a pass mark, and show me how I did at the end. I also wanted to do this without affecting my normal reviews or FSRS scheduling.

So I built **Assessment Mode for Anki**.

It's an independent desktop add-on that uses your existing notes as a question bank. The idea is to complement Anki's regular review process, not replace it, and it isn't tied to a particular subject, exam or note type.

![Assessment Mode in Practice mode](https://raw.githubusercontent.com/cdmoro/anki-assessment-mode/main/docs/release/screenshots/02-practice-feedback.png)

## What can you do with it?

- **Practice or take an exam.** Get immediate feedback and hints in Practice, or take a sequential, optionally timed exam with feedback after submission.
- **Create your own mock exams.** Pick a deck or parent deck, set the number of questions and pass mark, and shuffle questions and answers. You can also prioritize cards you've forgotten most often.
- **Use different question formats.** Single and multiple-answer multiple choice, True/False, typed answers and free recall. Choice questions are graded automatically, while open answers are self-graded against the reference.
- **Track your progress.** Review mistakes, retry assessments, resume unfinished sessions, save presets and compare your scores over time.

![Assessment results](https://raw.githubusercontent.com/cdmoro/anki-assessment-mode/main/docs/release/screenshots/06-results.png)

There’s also an experimental option that turns ordinary Q&A notes into multiple-choice questions by using answers from other notes as distractors. It works best with homogeneous decks; generated options can sometimes be unrelated, ambiguous or also correct.

The add-on works independently of note-type names and other add-ons. Common field structures are recognized automatically, and reusable field mappings let you configure other field-based note types. Cloze and Image Occlusion are not supported yet, and original card templates are not executed.

## How am I doing over time?

You can see your assessment history independently of Anki's normal reviews, and the five latest attempts appear directly on the main deck list so you can start or retry an assessment in one click.

![Recent assessments in Anki's deck list](https://raw.githubusercontent.com/cdmoro/anki-assessment-mode/main/docs/release/screenshots/08-home-recent-assessments.png)

## Download and documentation

- [AnkiWeb — install the add-on](ANKIWEB_URL)
- [Documentation — guides and screenshots](https://anki-assessment-mode.netlify.app/)
- [GitHub — source code and issue tracker](https://github.com/cdmoro/anki-assessment-mode)

Once installed, you can start an assessment from **Tools → Assessment Mode → Start assessment…**, or directly from a deck's overview.

This is the first public release, so I’d love to hear what you think, especially if you're using Anki to prepare for exams. I'm particularly interested in how it fits into different study workflows and what kinds of assessments would be useful to you.

Thanks!
