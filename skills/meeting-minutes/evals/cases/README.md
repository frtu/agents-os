# Evals — meeting-minutes

Behaviour cases pinning this skill's contract. Copy `../_templates_` conventions from `skill-maintainer`'s eval-case template: one case per behaviour, input → run → assertions → result.

## Registry

| Case | Behaviour | Kind | File |
|------|-----------|------|------|
| A | Mode selection: "recap for the thread" routes to key-points, not full Q&A | agent | [a-mode-selection.md](a-mode-selection.md) |
| B | Combined order: key points on top, detail below | agent | [b-combined-order.md](b-combined-order.md) |
| C | Agreed-only discipline: contested items never phrased as settled | agent | [c-agreed-only.md](c-agreed-only.md) |
| D | Script check: templates carry the contracted sections and no leak patterns | script | [d-template-contract.md](d-template-contract.md) |
| E | Invoked with case B (hiring interview): interview header, Candidate's Questions, no scores, no staging | agent | [e-invoked-hiring-interview.md](e-invoked-hiring-interview.md) |

Run the script case:

```bash
python3 -m unittest discover -s scripts -p 'test_*.py'
```
