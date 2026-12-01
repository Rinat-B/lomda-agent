# Desktop acceptance (v1.0.0-rc3)

`desktop/scripts/screenshots.py --acceptance` against `agent --serve --fake-llm` (fake model, no cost),
with the UI built from `desktop/ui` (Vite) and a throwaway data folder. Edge, 1366x900. Results in
`results.json`: 6/6 passed.

| # | Check | Result | Screenshots |
|---|-------|--------|-------------|
| 1 | My messages are shown, also my answers at the gates (buttons as short lines) | pass | 05 |
| 2 | A dropped file (a real drop event with the file's bytes) and a request reach gate 1 | pass | 01, 02 |
| 3 | A change gets an explicit answer: "added TIRES", then "the map did not change" | pass | 03, 04 |
| 4 | "Continue a conversation" (list with buttons) and `/resume 1`, with the history before the gate | pass | 06-09 |
| 5 | "Create summary" downloads the owner's summary (request, topics, gates, questions, result, appendix) | pass | 12, `summary.txt` |
| 6 | The lesson is saved and opens inside the app | pass | 10, 11 |

The fake model writes English placeholders ("Topic 1", "FAKE ANSWER"); the Hebrew is the app's own text.
