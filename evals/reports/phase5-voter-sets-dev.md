# Phase 5 voter-set experiment (dev split)

- 50 claims, 994 critical fields; every subset of `gemini-3.6-flash`, `claude-haiku-5-5`, `gpt-6-luna` re-voted from the stored votes
- Gate: a field passes only at full agreement (min_agreement 1.0)

| Voters | Cost/claim | Clean | Messy | Gate pass | Wrong at full agreement | ECE | Frontier |
|---|---|---|---|---|---|---|---|
| gpt-6-luna | $0.0017 | 99.8% | 99.7% | 100.0% | 2 | n/a | yes |
| claude-haiku-5-5 | $0.0025 | 99.8% | 98.9% | 100.0% | 5 | n/a |  |
| claude-haiku-5-5+gpt-6-luna | $0.0042 | 99.8% | 98.9% | 99.3% | 0 | 0.0015 | yes |
| gemini-3.6-flash | $0.0235 | 99.5% | 98.9% | 100.0% | 7 | n/a |  |
| gemini-3.6-flash+gpt-6-luna | $0.0251 | 99.5% | 98.9% | 99.1% | 0 | 0.0025 |  |
| gemini-3.6-flash+claude-haiku-5-5 | $0.0260 | 99.5% | 98.9% | 99.0% | 1 | 0.0020 |  |
| gemini-3.6-flash+claude-haiku-5-5+gpt-6-luna | $0.0276 | 100.0% | 99.7% | 98.7% | 0 | 0.0034 |  |

Wrong at full agreement counts critical fields that are wrong although every voter in the set agreed, so the gate lets them through. A single model always agrees with itself, so every error it makes counts. A set is on the frontier when no other set is both cheaper and lets fewer errors through.
