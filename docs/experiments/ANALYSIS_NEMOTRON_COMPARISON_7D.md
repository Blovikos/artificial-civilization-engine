# ACE Civilization v2 — first matched provider comparison (HTTP 401)

**Evidence:** [Actions run 43020397706](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43020397706), November 11, 2026; main commit `f15445942d9dd69185c63260362265bf2b80b7bf`.

The one-shot matched experiment used seed 77, 40 residents, eight organizations, seven authoritative virtual days, Python 3.11 and the ordinary world scheduler. It ran two independent worlds from nominally identical scenario inputs: deterministic policy and OpenRouter `nvidia/nemotron-3.5-super-vl:free`.

## Results

| Metric | Deterministic | OpenRouter |
|---|---:|---:|
| Actual elapsed virtual days | 7.009 | 7.009 |
| Completed production orders | 8 | 8 |
| Work accepted | 8 | 8 |
| Work opportunities skipped | 48 | 48 |
| Worker absent | 44 | 44 |
| Manager absent | 4 | 4 |
| Insufficient treasury | 0 | 0 |
| Production unavailable | 0 | 0 |
| Work rejected | 0 | 0 |
| Enterprise purchases | 4 | 0 |
| Executed enterprise decisions | 7 | 0 |
| Rejected enterprise decisions | 0 | 7 |
| Attempted OpenRouter API requests | 0 | 5 |
| Provider-reported tokens | 0 | 0 |
| Validated remote decisions | N/A | 0 |

The OpenRouter phase returned `http_401` on all five attempted calls, followed by two local `budget_exhausted` rejections. The strict live validation correctly marked the overall workflow **failed**, while artifact upload and the comparison summary succeeded. The secret was present in the Actions environment, but its usability was **not** confirmed; an HTTP 401 represents authorization failure, potentially an invalid, revoked, expired or incorrectly stored key. Do not paste keys into a chat, issue or log. Re-check the currently active OpenRouter key and re-save it as the repository Actions secret `OPENROUTER_API_KEY`.

**Do not infer Nemotron's decision quality from this failed live run:** no response was authorized. The successful Nemotron smoke on an earlier revision (run 43014845256) is separate historical evidence; the current key/authentication state changed or differs in some way that cannot be established from sanitized logs alone.

## Main substantive finding

The corrected world clock now targets the actual seven-day horizon, not seven arbitrary batches of scheduler invocations. The initial labor cycle remains very fragile: 48 of 56 possible job opportunities went unused, all due to worker/manager **absence from the workplace**, not stock or financial shortage. This suggests a major subsequent architectural goal: schedule-aware voluntary workplace attendance, local knowledge of work obligations, paid shifts and household livelihood needs, without teleporting actors or overriding autonomous decisions.

The LLM experiment should be rerun with a fresh authorized key under the existing manual workflow, initially `max_calls=3` or `5`, then compare successful validated actions against the deterministic baseline. No automatic repeated live requests should be initiated merely to work around authorization failure.


## Verified authorized retry (attempt #2)

The same GitHub Actions workflow run [43020397706](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43020397706) was rerun with the user's renewed `OPENROUTER_API_KEY` repository secret, **without changing the code or world configuration**. Attempt #2 completed successfully on November 11, 2026.

Provider inference was successfully authorized: 5 API calls, 4,184 provider-reported tokens, **5 validated structured model replies**. These all proposed `no_action`; therefore 0 enterprise operating actions and 0 enterprise purchases were performed by the Nemotron scenario. Two later scheduling opportunities were rejected as `budget_exhausted`, after the maximum of five attempts was reached; these are not failed JSON responses.

The matched seven-day deterministic baseline reached 7.009 virtual days, completed eight production orders, executed seven enterprise operations and made four enterprise purchases. The Nemotron world also reached 7.009 days and completed eight production orders through the deterministic labor opportunity mechanism. Both scenarios recorded 48 skipped labor opportunities: 44 worker absence and four manager absence, zero insufficient-funds or input-stock skips.

**Interpretation:** this establishes successful authenticated model integration and structured-output reliability for five requests, **not** superior economic performance. The deterministic policy is more economically active in this one low-budget run. The model policy currently has no explicit firm-level success targets for local trade, profitability or input shortages beyond the limited `EnterpriseRequest`, and the comparison is not a statistically representative multi-seed study. Provider key expiry was reported by the user as the reason for the original 401s; future runs should use a nonexpired appropriately scoped secret. Do not embed the secret in logs or artifacts.
