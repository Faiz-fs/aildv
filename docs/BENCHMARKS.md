# Benchmarks

Status: **partial.** AILDV's own timings and the feature-context reading-list
size were measured on six real repositories (below). The with/without-AILDV
**coding-agent comparison** — follow-up prompts, token use, completion,
correctness — was **not** run, because it needs a controlled agent session that
this environment cannot produce.

**No percentage or time-saving claim is made anywhere in this project.** The
"reading-list reduction" below is a count of files, not a time saving, and it is
not evidence that work got faster. Any claim of that kind would be unmeasured.

## Measured: AILDV command timings and context-bundle size

Reproduce with `python tools/benchmark_local.py`. Windows 11, Python 3.13,
`aildv` 0.9.0, cold process each call.

| Repository | inspect | verify | feature plan | source files | context bundle | reading-list reduction |
| --- | --- | --- | --- | --- | --- | --- |
| .NET (`emsiauth`) | 0.48s | 0.48s | 0.47s | 240 | 40 | 83% |
| Java (`lens-api`) | 0.35s | 0.36s | 0.36s | 9 | 8 | 11% |
| Python (`salary-boosting-skills`) | 0.37s | 0.42s | 0.41s | 12 | 1 | 92% |
| Go (`tasks-api`) | 0.36s | 0.39s | 0.39s | 17 | 1 | 94% |
| React+Vite (`hisaab-web`) | 0.33s | 0.33s | 0.33s | 16 | 0 | 100% |
| Flutter (`hisaab`) | 0.43s | 0.43s | 0.43s | 102 | 1 | 99% |

Notes on honesty:

- "context bundle" is the number of files `feature context` asks an agent to
  read (capped at 25 in the bundle; the table shows the plan's file list).
- The .NET row hit the 40-file cap, so 83% is a floor, not an optimum.
- The React+Vite row is **0 files because the request keywords matched no
  source file**, not because AILDV narrowed well. A zero bundle is a miss to
  investigate, not a win.
- The Java row's 11% reflects a broad request ("add a new lens endpoint") that
  matched most files; a narrower request reduces more.
- Timings are single runs, not averaged; they show the tool is fast enough to
  run inline, nothing more.

## Not measured: with/without AILDV, with a coding agent

Run this for each repository and feature; record raw numbers only.

1. **Baseline (no AILDV).** Give the agent the feature request with no AILDV
   commands. Record:
   - follow-up prompts needed
   - tokens used (from the agent's usage report, where available)
   - wall-clock time to the first correct change
   - requirements missed (list them)
   - completed? correct? docs updated? (yes/no each)
2. **With AILDV.** Same request, but the agent starts with
   `aildv feature plan "<request>" .`, then uses
   `aildv verify . --run --json` and `aildv diagnose`. Record the same fields,
   plus:
   - test-discovery accuracy (did the plan match the tests actually needed?)
   - did AILDV's evidence match reality (no false passes)?
3. Repeat on at least three repositories/types.

### Recording template

| Metric | Baseline | With AILDV |
| --- | --- | --- |
| Follow-up prompts | | |
| Tokens used | | |
| Time to understand repo | | |
| Requirements missed | | |
| Test-discovery accuracy | n/a | |
| Completed? | | |
| Docs complete? | | |
| Correct? | | |

## Rules

- Record raw numbers, not impressions.
- If a metric cannot be measured, write "not measurable" — do not estimate.
- Do not cite any third-party tool's published savings as AILDV's result.
- Only numbers recorded here may be cited in the README or elsewhere.
