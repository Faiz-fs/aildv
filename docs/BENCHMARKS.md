# Benchmarks

Status: **NO NUMBERS MEASURED.** The v0.9.0 benchmark gate is NOT passed.

The roadmap requires a with-AILDV vs without-AILDV comparison on the same
feature and baseline, measuring: follow-up prompts, token use (where
measurable), time to understand the repository, missed requirements, test
discovery accuracy, completion, docs completeness, and correctness.

No such measurement was run in this environment: it requires a controlled
session with a coding agent on a real repository, which cannot be produced
here. **No percentage or time-saving claim is made anywhere in this project.**
Any such claim would be unmeasured and therefore false.

## What the human must run

For each repository and feature:

1. **Baseline (no AILDV).** Give the agent the feature request with no AILDV
   commands. Record:
   - number of follow-up prompts needed
   - tokens used (from the agent's usage report, where available)
   - wall-clock time to first correct change
   - requirements missed (list)
   - whether the change completed and was correct (yes/no)
   - whether docs were updated (yes/no)
2. **With AILDV.** Same request, but the agent starts with
   `aildv feature plan "<request>" .` and uses `aildv verify . --run --json`
   and `aildv diagnose`. Record the same fields, plus:
   - test discovery accuracy (did AILDV's plan match the tests actually needed?)
   - whether AILDV's evidence matched reality (no false passes)
3. Repeat on at least three repositories/types.

## Recording template

| Metric | Baseline | With AILDV |
| --- | --- | --- |
| Follow-up prompts | | |
| Tokens used | | |
| Time to understand repo | | |
| Requirements missed | | |
| Test discovery accuracy | n/a | |
| Completed? | | |
| Docs complete? | | |
| Correct? | | |

## Rules

- Record raw numbers, not impressions.
- If a metric cannot be measured, write "not measurable" — do not estimate.
- Do not cite any third-party tool's published savings as AILDV's result.
- Only numbers recorded here may be cited in the README or elsewhere.
