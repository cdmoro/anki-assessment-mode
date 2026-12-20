# Development

## Build and install on macOS

Run these commands from the repository root:

```sh
make build-addon
make install-addon
```

`make build-addon` packages the Python files and manifest from `anki_exam_mode/` into `dist/anki-assessment-mode.ankiaddon`. The archive puts the add-on files at its root. The internal package ID and existing profile filenames retain their original names for compatibility, so updating preserves presets, mappings, pending sessions, exclusions, and history.

`make install-addon` builds the package, quits Anki, replaces the Assessment Mode files under `~/Library/Application Support/Anki2/addons21/anki_exam_mode`, and reopens Anki. Close any dialogs or finish an import first. Presets and field mappings are stored in the Anki profile.

## Disposable development profile

From the project root, prepare a fresh Anki data directory containing a temporary test profile, sample questions, and a symlink to the add-on source:

```sh
anki_app=/Applications/Anki.app
anki_python="$anki_app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
exam_base=$(mktemp -d /tmp/anki-exam-mode.XXXXXXXX)
PYTHONPATH="$anki_app/Contents/Resources/app_packages" QT_QPA_PLATFORM=offscreen \
  "$anki_python" tests/desktop_smoke.py "$exam_base" --prepare
```

Quit any running Anki instance, then launch Anki with the temporary base and profile. Anki enforces a single instance, so launching while another copy is running can bring that copy forward.

```sh
"$anki_app/Contents/MacOS/Anki" -b "$exam_base" -p 'Exam Mode Test'
```

Choose **Tools → Assessment Mode → Start assessment…**, select **Exam Mode Samples**, and set the question count to **4**. The child deck is included automatically. If prompted to map **Exam Mode Custom Choices**, choose **Multiple choice**, select **Prompt** as the question and **Key** as the correct answer key, then select **Choice 1**, **Choice 2**, and **Choice 3** in the option slots. The same mapping is reused on subsequent exams. Restart the test instance after editing the source.

You can also open any deck and click **Assessment…** below **Study Now** to set up a session for that deck. If the study button is unavailable (for example, after finishing the daily reviews), the action is available in the bottom bar.
When opening **Assessment setup** from **Tools**, use the **Deck** selector to select one deck. A parent deck includes all its subdecks. By default, the last-used settings for that deck (including Practice/Exam) are restored automatically, whether you open setup from Tools or a deck overview. Settings are saved by deck ID when a session starts, not when setup is cancelled. You can turn this behavior off in Settings.

The test profile also includes **Life in the UK · Practice Lab**, a larger sample bank with 24 questions in each of three subdecks. It includes choice questions with local images and up to ten options, recall notes, a reversed note, and cards with simulated lapse counts and review intervals. The nested **Diagnostics** deck contains one deliberately invalid answer key. To test the whole bank, select the parent and request 24 questions with **Random**, **Most often forgotten (Most lapses)**, or **Shorter review gaps (Increasing intervals)**.

For **Practice Lab · Custom Choices**, choose **Multiple choice** and map **Prompt** to Question, **Key** to Correct answer key, **Rationale** to Explanation, and **Reference** to Source. Select **First**, **Second**, and **Third** in order. **Auto-detect** recognizes the option text as the answer key.

## Architecture and tests

`engine.py` normalizes field values, creates sessions, shuffles options, and grades responses without importing Anki or Qt. `question_bank.py` reads the collection. `mappings.py` handles profile-local configuration. `desktop.py` owns the Qt dialogs and timer. `card_actions.py` provides the lightweight note editor and Anki flags. `pending.py` manages resumable session snapshots; `history.py` stores completed attempts and `history_dialog.py` provides the history browser. `exam_widgets.py` contains the shared Qt styling and answer cards.

```sh
python3 -m unittest discover -s tests -v
```

With the temporary profile prepared and closed, run the smoke test twice. The first run saves the custom field mappings through the desktop form. The second reloads them and verifies that time expiry can submit during the confirmation dialog. Both runs exercise random and ranked sampling from the larger bank, check that a local image renders, and compare collection rows before and after the exam. They use the installed Anki backend, the add-on loader, and real Qt widgets in offscreen mode.

```sh
for run in 1 2; do
  PYTHONPATH="$anki_app/Contents/Resources/app_packages" QT_QPA_PLATFORM=offscreen \
    "$anki_python" tests/desktop_smoke.py "$exam_base" || break
done
```

## Documentation

The user documentation is written in Markdown using VitePress. Node.js 22 is the deployment baseline.

```sh
npm ci
npm run docs:dev
npm run docs:build
npm run docs:preview
```

The production site is generated in `docs/.vitepress/dist`. Deployment settings live in `netlify.toml` and `.github/workflows/docs.yml`. Release drafts and screenshots are maintained under `docs/release`; draft pages are excluded from the public site.

To preview the site under a GitHub Pages project path:

```sh
DOCS_BASE=/anki-exam-mode/ npm run docs:build
DOCS_BASE=/anki-exam-mode/ npm run docs:preview
```
