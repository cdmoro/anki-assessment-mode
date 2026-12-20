# Assessment Mode for Anki

**Turn your Anki decks into practice tests and mock exams.**

Assessment Mode is an Anki Desktop add-on that uses your existing notes as a question bank. Practise at your own pace or simulate exam conditions, then review your mistakes and track your performance — independently of your regular Anki reviews. Assessment grading does not change card scheduling, FSRS or Anki's review history.

![Practice mode with immediate feedback](docs/release/screenshots/02-practice-feedback.png)

## Features

- **Practice and Exam modes:** immediate feedback and free navigation in Practice; sequential questions, optional time limits and delayed feedback in Exam.
- **Configurable assessments:** use a deck and its subdecks, set the question count and pass mark, choose random or ranked questions, and shuffle answer options.
- **Flexible question formats:** single- and multiple-answer choice questions, True/False, typed answers, free recall and experimental generated multiple choice.
- **Grading and hints:** automatic choice grading, manual self-assessment for open questions, optional explanations and progressive hints.
- **Progress tracking:** results, mistake review, score history, saved sessions, presets and one-click retries from the deck list.
- **Custom note types:** reusable field mappings, local images and Anki audio, keyboard shortcuts, light/dark appearance and accent colours.

![Recent assessments on Anki's main deck list](docs/release/screenshots/08-home-recent-assessments.png)

**More screenshots:** [Assessment setup](docs/release/screenshots/01-setup.png) · [Timed exam](docs/release/screenshots/04-timed-exam.png) · [Results](docs/release/screenshots/06-results.png) · [History](docs/release/screenshots/07-history.png) · [Progressive hints](docs/release/screenshots/03-recall-hint.png) · [Open-answer grading](docs/release/screenshots/05-self-grading.png).

## Getting started

Once installed, restart Anki and open a deck. Click **Assessment…**, or use **Tools → Assessment Mode → Start assessment…**. Choose Practice or Exam, configure the rules and start.

Assessment Mode is independent of note-type names, templates and other add-ons. It recognizes familiar field structures automatically and offers reusable field mappings for other note types. Cloze, Image Occlusion and complex card templates are not currently supported. Generated multiple-choice options are experimental and work best with homogeneous question banks; review the generated alternatives before relying on them for a formal exam.

Assessment data is stored locally in your Anki profile and does not sync through AnkiWeb. Anki Desktop is required.

## Documentation

**[Read the online documentation](https://anki-assessment-mode.netlify.app/)** or browse the [user guide in this repository](docs/guide/getting-started.md). It covers assessments, note mapping, generated choices, hints, history, presets and troubleshooting.

The documentation website is built with VitePress:

```sh
npm ci
npm run docs:dev
```

See [documentation deployment](DEPLOYMENT.md) for Netlify and GitHub Pages. The production build is generated with `npm run docs:build`.

## Development

On macOS, build and install the package locally:

```sh
make test
make build-addon
make install-addon
```

See the [development guide](docs/development.md) for architecture, disposable Anki test profiles, and desktop smoke tests. The [release kit](docs/release/README.md) includes the AnkiWeb description, forum draft and screenshots.
