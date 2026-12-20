# Assessment setup

Choose a deck, a mode and a set of rules before starting. You can reuse the same rules for a different deck and mode by saving a [preset](../management/presets.md).

![Configure an assessment](../release/screenshots/01-setup.png)

## Select your question bank

Selecting a parent deck includes all its subdecks. For instance, ten subdecks with 24 compatible notes each form a bank of 240 questions. Specify 24 questions to sample a mock exam from across the whole parent deck.

The question bank summary distinguishes compatible, excluded, incompatible and unmapped notes. Each note contributes at most one question. If fewer usable questions are available than requested, the session uses the available questions; check the resulting pass mark, especially if it is expressed as an absolute number.

## Assessment rules

| Setting | Description |
| --- | --- |
| Questions | Number of questions to include. |
| Pass mark | Required percentage or number of correct answers. |
| Time limit | Minutes allowed. Set to 0 for unlimited time. |
| Question order | Random, ranked or custom order. |
| Open questions | How to answer Q&A notes, including generated choices. |
| Hints | Practice only, Practice and exam, or Disabled. |
| Shuffle answer options | Randomize choice order independently of question order. |
| Recall only | Hide choices and answer each question from memory. |
| Require all answers | Prevent skipping and early manual submission. |

The pass mark as a percentage applies to the actual number of questions. Both modes support an optional time limit.

## Question order

| Order | How questions are ranked |
| --- | --- |
| Random | Random sample. |
| Most often forgotten (Most lapses) | Prioritizes cards that have lapsed most often. |
| Shorter review gaps (Increasing intervals) | Prioritizes shorter positive review intervals. |
| Oldest added first / Latest added first | Orders notes by creation. |
| Card position | Uses new-card position or recorded original position. |
| Custom field | Orders by a note field such as Position or Number using natural sorting. |

### Ranking details

**Question order** ranks the compatible questions across all selected decks and subdecks before applying the question limit. Choose **Random**, **Most often forgotten (Most lapses)**, **Shorter review gaps (Increasing intervals)**, **Oldest added first**, **Latest added first**, **Card position**, or **Custom field**. Lapses and intervals come from Anki. Questions without a review interval go last in **Shorter review gaps (Increasing intervals)**. If a note has multiple cards in the selected decks, its highest lapse count or shortest positive interval determines its rank. Card position uses the current new-card position or the recorded original position for studied cards, using the lowest available position for sibling cards. Custom field lets you choose any note field in the deck or its subdecks; numeric values and text with numbers are sorted naturally (2 before 10). Both support Asc/Desc; missing values always go last, and ties preserve creation order. Field and direction are saved with your deck settings and presets.

## Answering and submission

**Require all answers** requires an answer to continue and locks manual submission until every question has an answer. In **Exam**, advancing from an open question with the text field blank counts as answering it mentally. Explicitly skipping a blank question (when Require all answers is off) leaves it unanswered, as does ending the exam early or timing out before submitting a blank question. Timed sessions submit when time runs out.

## Last-used settings

The last-used rules and mode are remembered for each deck by default, when a session starts (not when setup is cancelled). Change this preference under **Tools → Assessment Mode → Settings…**.
