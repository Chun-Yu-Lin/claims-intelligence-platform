# Phase 5 voter-set experiment (test split)

- 50 claims, 993 critical fields; every subset of `gemini-3.6-flash`, `claude-haiku-5-5`, `gpt-6-luna` re-voted from the stored votes
- Gate: a field passes only at full agreement (min_agreement 1.0)

| Voters | Cost/claim | Clean | Messy | Gate pass | Wrong at full agreement | ECE | Frontier |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.0017 | 99.8% | 99.8% | 100.0% | 2 | n/a | yes |
| claude-haiku-5-5 | $0.0025 | 99.2% | 99.4% | 100.0% | 7 | n/a |  |
| claude-haiku-5-5+gpt-6-luna | $0.0042 | 99.2% | 99.4% | 99.1% | 0 | 0.0025 | yes |
| gemini-3.6-flash | $0.0234 | 99.2% | 98.7% | 100.0% | 10 | n/a |  |
| gemini-3.6-flash+gpt-6-luna | $0.0250 | 99.2% | 98.7% | 98.8% | 0 | 0.0040 |  |
| gemini-3.6-flash+claude-haiku-5-5 | $0.0259 | 99.2% | 98.7% | 98.7% | 2 | 0.0035 |  |
| gemini-3.6-flash+claude-haiku-5-5+gpt-6-luna | $0.0275 | 99.6% | 100.0% | 98.3% | 0 | 0.0037 |  |

Wrong at full agreement counts critical fields that are wrong although every voter in the set agreed, so the gate lets them through. A single model always agrees with itself, so every error it makes counts. A set is on the frontier when no other set is both cheaper and lets fewer errors through.
