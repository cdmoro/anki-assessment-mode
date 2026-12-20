# [New add-on] Assessment Mode for Anki — turn your decks into practice tests and mock exams

Hi everyone!

I've been using Anki to prepare for the Life in the UK test, and one thing I kept wanting was a way to take a mock exam using the questions I already had in my decks.

Anki is great for spaced repetition, but sometimes I want to see how much I actually know under exam conditions: a random set of questions, a time limit, a pass mark, and a score at the end. I didn't want those attempts to affect my normal reviews or FSRS scheduling either.

So I built **Assessment Mode for Anki**, a desktop add-on that uses your existing notes as a question bank. It is designed to complement regular Anki reviews, not replace them, and it isn't tied to any particular subject or exam.

## What can you do with it?

- **Practice:** move freely between questions, verify answers immediately, and get explanations and progressive hints when available.
- **Exam:** answer questions in order without going back, with optional time limits and feedback only after submission.
- **Use your existing decks:** create assessments from a single deck or from a parent deck and its subdecks.
- **Mix different question types:** single-answer and multiple-answer questions, True/False, and open questions with typed answers or mental recall. Multiple-choice answers are graded automatically; open answers are self-graded against the reference answer.
- **Configure your assessments:** choose the number of questions, pass mark, question order, answer shuffling, and more. You can also prioritize cards you've forgotten most often in Anki.
- **Track your progress:** review mistakes, retry assessments directly from Anki’s deck list, save reusable presets, resume unfinished sessions, and see how your scores change over time.

There's also an experimental option for generating multiple-choice questions from ordinary Q&A notes by using other answers from your deck as distractors. It works best with homogeneous decks containing similar questions and answers, and the generated options aren't guaranteed to make sense or be unambiguous.

## What about custom note types?

Assessment Mode is designed to work independently of note-type names, card templates and other add-ons. It recognizes familiar field structures automatically. For other note types, a reusable field mapping lets you tell the add-on which fields contain the question, answers, options, explanation, source or hint.

The first release focuses on field-based question types. Cloze, Image Occlusion and complex card templates are not currently supported.

## Screenshots

<!-- Upload directly to the forum, in this order:
     screenshots/01-setup.png
     screenshots/02-practice-feedback.png
     screenshots/04-timed-exam.png
     screenshots/06-results.png
     screenshots/07-history.png
     screenshots/08-home-recent-assessments.png
-->

Download: [AnkiWeb](ANKIWEB_URL)

Source code and issue tracker: [GitHub](GITHUB_URL)

Once installed, you can start an assessment from **Tools → Assessment Mode → Start assessment…**, or directly from a deck's overview.

This is the first public release, so I'd really appreciate feedback, especially from people using Anki to prepare for exams or working with unusual note types. I'd love to know how it fits into your workflow and what you think is missing.

Thanks!
