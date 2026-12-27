# Changes, Tests and Languages

Three additions. `/analyze`, `/analyze/local`, the verifier and existing exports keep their behaviour.

## Using them
1. Analyse a request as before. New tabs appear: **Changes**, **Tests**, **Languages**.
2. **Changes**: paste the client's next message. Check the type and target of each proposal, then approve, reject or ask the client.
3. **Tests**: generate criteria and tests from confirmed or approved requirements, then review them.
4. **Languages**: see how mixed-language text is read, and confirm or correct the meaning.
5. **Save project** keeps it in this browser. **Export project** downloads a backup file.

## New endpoints
`POST /language/interpret`, `POST /changes/reconcile`, `POST /tests/generate`.
`mode: "rules"` needs no API key. `mode: "ai"` uses the configured provider and the existing rate limit.

## Measured accuracy of the built-in rules
Labels were written by a separate AI agent that did not see the code. No person has reviewed them.

| Measure | Held-out set (60) | Tuning set (60) |
|---|---|---|
| Type of change correct | 45% | 72% |
| Target requirement correct | 68% | 82% |
| Ambiguous reported as clear | 3 of 26 | 0 of 19 |
| Clear reported as uncertain | 12 of 34 | 4 of 41 |
| Ambiguity detected | 23 of 26 | 19 of 19 |
| Contradictions detected | 3 of 10 | 7 of 10 |

Use the held-out column. The tuning column is optimistic because the rules were adjusted against it.
Re-run from `backend/`: `python -m eval.multilingual.run eval/multilingual/holdout.json`

## Limits
- AI mode was tested with a stand-in provider only, never a real model. Its accuracy is unmeasured.
- No server database or login, so nothing is shared between devices or users. That would need authentication first.
- Impact analysis follows recorded links and never estimates cost or time.
- The app has no task or module records, so impact is shown against deliverables, criteria and tests.
- Approved changes appear in the brief, questions, deliverables, print and copied text. The counts, advanced analysis and traceability export still describe the original analysis. A new requirement does not create a deliverable.
- Undo works newest first for each requirement.
- Edit mode changes are unverified by design and do not feed the register or tests.
- The non-English wording check on the main results uses rules only and can miss tentative wording.

## Measure the AI option
From `backend/`, with your key in `.env`:
`python -m eval.multilingual.run eval/multilingual/holdout.json --ai`
This sends the 60 test messages to your provider and costs API credit.
