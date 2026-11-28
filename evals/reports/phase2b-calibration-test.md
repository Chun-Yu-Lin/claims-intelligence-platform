# Phase 2b calibration (test split)

- 993 critical fields; voters: gemini-3.6-flash, claude-haiku-5-5, gpt-6-luna
- ECE 0.0037 (target ≤0.05)
- Gate at agreement ≥ 1: catches 2 of 2 errors (100.0%); flags 15 of 991 correct fields (1.5%)

## Reliability

| Agreement | Fields | Accuracy |
|---|---|---|
| 1 | 976 | 100.0% |
| 0.6667 | 17 | 88.2% |

## What each model adds

Votes re-counted for each subset of models. A single model has no agreement signal, so only its accuracy is shown.

| Voters | Accuracy | ECE | Errors caught | Correct fields flagged |
|---|---|---|---|---|
| gemini-3.6-flash | 99.0% | | | |
| claude-haiku-5-5 | 99.3% | | | |
| gpt-6-luna | 99.8% | | | |
| gemini-3.6-flash+claude-haiku-5-5 | 99.0% | 0.0035 | 8/10 | 5/983 |
| gemini-3.6-flash+gpt-6-luna | 99.0% | 0.0040 | 10/10 | 2/983 |
| claude-haiku-5-5+gpt-6-luna | 99.3% | 0.0025 | 7/7 | 2/986 |
| gemini-3.6-flash+claude-haiku-5-5+gpt-6-luna | 99.8% | 0.0037 | 2/2 | 15/991 |
