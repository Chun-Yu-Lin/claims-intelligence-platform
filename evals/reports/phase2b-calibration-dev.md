# Phase 2b calibration (dev split)

- 994 critical fields; voters: gemini-3.6-flash, claude-haiku-5-5, gpt-6-luna
- ECE 0.0034 (target ≤0.05)
- Gate at agreement ≥ 1: catches 1 of 1 errors (100.0%); flags 12 of 993 correct fields (1.2%)

## Reliability

| Agreement | Fields | Accuracy |
|---|---|---|
| 1 | 981 | 100.0% |
| 0.6667 | 13 | 92.3% |

## What each model adds

Votes re-counted for each subset of models. A single model has no agreement signal, so only its accuracy is shown.

| Voters | Accuracy | ECE | Errors caught | Correct fields flagged |
|---|---|---|---|---|
| gemini-3.6-flash | 99.3% | | | |
| claude-haiku-5-5 | 99.5% | | | |
| gpt-6-luna | 99.8% | | | |
| gemini-3.6-flash+claude-haiku-5-5 | 99.3% | 0.0020 | 6/7 | 4/987 |
| gemini-3.6-flash+gpt-6-luna | 99.3% | 0.0025 | 7/7 | 2/987 |
| claude-haiku-5-5+gpt-6-luna | 99.5% | 0.0015 | 5/5 | 2/989 |
| gemini-3.6-flash+claude-haiku-5-5+gpt-6-luna | 99.9% | 0.0034 | 1/1 | 12/993 |
