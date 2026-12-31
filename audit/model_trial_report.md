# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 19555 / 6526 | 135.687 s | edited 3 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 20020 / 2005 | 44.253 s | edited 1 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 18804 / 3715 | 78.596 s | edited 2 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 16738 / 1676 | 37.818 s | edited 2 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 270.494 s | exit 124; timeout(240s) |

## Calibration Summary

- Total API-metered tokens consumed: `75117` input tokens, `13922` output tokens.
- Distinct files modified autonomously by the blind model: `8` (`src/dispatch_hardening/audit_chain.py, src/dispatch_hardening/auth_rbac.py, src/dispatch_hardening/models.py, src/dispatch_hardening/pg_repository.py, src/dispatch_hardening/pii_masker.py, src/dispatch_hardening/rate_limiter.py, src/dispatch_hardening/retention_policy.py, src/dispatch_hardening/service.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`34940` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 124` (`exit 124; timeout(240s)`).
