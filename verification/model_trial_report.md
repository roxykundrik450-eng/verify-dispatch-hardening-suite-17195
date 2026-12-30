# Isolated replay report

One isolated headless replay was run before delivery in disposable copies of this package, with no network. The empty submission (untouched starter) faced the behavior suite first, then the reference evolution, then the alternative implementation. Timings below are measured; token figures are character based estimates of the instruction and patch sizes.

| Step | Exit | Tests | Failures | Wait ms | Input tokens est | Output tokens est |
| --- | --- | --- | --- | --- | --- | --- |
| empty_submission_baseline | 1 | 70 | 26 | 87 | 838 | 0 |
| reference_evolution | 0 | 70 | 0 | 94 | 838 | 3471 |
| alternative_evolution | 0 | 70 | 0 | 2190 | 838 | 3895 |

Result: the empty submission failed and both evolutions passed, which is the oracle contrast the task is graded on. The raw record is `verification/model_trial_log.jsonl`.
