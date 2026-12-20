# First public release — publishing kit

- [Forum announcement](forum-post.md) — proposed title and Markdown copy.
- [AnkiWeb description](ankiweb-description.html) — HTML copy ready to paste with selected screenshots hosted in the GitHub repository. Verify that the repository is public and images load before publishing; append the forum discussion link once available.
- The dialogs are captured from a disposable Anki profile; its sample notes and assessment history are demonstration data, not personal records. The home screenshot uses Anki's deck-browser and toolbar renderers with the real add-on hook and Anki's bundled styles, captured in headless Chromium.

## Screenshot gallery

Use the first six in the public listing (the remaining two are optional). For the forum, upload them as attachments; for AnkiWeb, host images publicly and insert their URLs.

| Screenshot | Caption |
| --- | --- |
| [01-setup.png](screenshots/01-setup.png) | Create an assessment from a deck or parent deck, with configurable exam rules. |
| [02-practice-feedback.png](screenshots/02-practice-feedback.png) | Practice with immediate feedback, explanations and question navigation. |
| [04-timed-exam.png](screenshots/04-timed-exam.png) | Take a timed exam with feedback withheld until submission. |
| [06-results.png](screenshots/06-results.png) | Review your score, pass mark, time and mistakes. |
| [07-history.png](screenshots/07-history.png) | Track your performance across practice sessions and exams. |
| [08-home-recent-assessments.png](screenshots/08-home-recent-assessments.png) | See the most recent assessments and start or retry directly from the main deck list. |
| [03-recall-hint.png](screenshots/03-recall-hint.png) | Ask for progressive hints before revealing a reference answer. |
| [05-self-grading.png](screenshots/05-self-grading.png) | Compare typed or mental answers against reference answers and self-grade. |

## Before publishing

- Confirm the package name, release version and supported Anki versions (do not claim untested versions).
- Run `make test` and `make build-addon`, then install/test the exact built archive.
- Publish the repository with the chosen open-source license, if not already public.
- Verify the screenshot URLs, replace the forum draft's `ANKIWEB_URL`, and append the forum discussion link to the AnkiWeb description.
- Optionally add a dark-mode screenshot.
- Preview both public posts before submitting.

## Regenerate the screenshots on macOS

Use the bundled Anki Python and Qt, with no need to close Anki or touch your personal collection:

```sh
anki_app=/Applications/Anki.app
PYTHONPATH="$anki_app/Contents/Resources/app_packages" QT_QPA_PLATFORM=offscreen \
  "$anki_app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3" \
  utils/release_screenshots.py
```

To also capture the home screen, add `--chromium /path/to/chrome-headless-shell` to the command. The headless browser renders only local demonstration HTML.
