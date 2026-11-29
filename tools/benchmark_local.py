"""Measure AILDV's own command timings and context-bundle size on real repos.

This is a *partial* benchmark: it measures what can be measured without a
coding agent. The with/without-AILDV agent comparison (follow-up prompts, token
use, completion) is NOT measured here and must be run by a human; see
docs/BENCHMARKS.md.

Usage: python tools/benchmark_local.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

AILDV = str(Path(__file__).resolve().parent.parent / ".venv" / "Scripts" / "aildv.exe")

REPOS = {
    ".NET": r"E:\GitProg\clone\emsiauth-master",
    "Java": r"E:\GitProg\clone\lens-api-build-master",
    "Python": r"E:\GitProg\clone\salary-boosting-skills-master",
    "Go": r"E:\GitProg\clone\tasks-api-master",
    "React+Vite": r"E:\GitProg\hisaab-web",
    "Flutter": r"E:\GitProg\hisaab",
}

REQUESTS = {
    ".NET": "add rate limiting to the auth service",
    "Java": "add a new lens endpoint",
    "Python": "add caching to the salary model lookup",
    "Go": "add pagination to the tasks list endpoint",
    "React+Vite": "add a dark mode toggle",
    "Flutter": "add a transaction filter",
}


def timed(args: list[str]) -> tuple[float, int, str]:
    started = time.perf_counter()
    completed = subprocess.run(
        [AILDV, *args], capture_output=True, text=True, errors="replace",
        timeout=600, check=False,
    )
    return round(time.perf_counter() - started, 2), completed.returncode, completed.stdout


def main(argv: list[str] | None = None) -> int:
    print(f"{'repo':<12} {'inspect':>8} {'verify':>8} {'plan':>8} "
          f"{'src files':>9} {'bundle':>7} {'reduction':>9}")
    rows = []
    for label, path in REPOS.items():
        inspect_s, _, inspect_out = timed(["inspect", path, "--json"])
        verify_s, _, _ = timed(["verify", path, "--json"])
        plan_s, _, plan_out = timed(["feature", "plan", REQUESTS[label], path, "--json"])

        try:
            inspect = json.loads(inspect_out)
            source_files = sum(
                len(paths) for label_name, paths in inspect["matched_files"].items()
                if label_name.endswith("source")
            )
        except (json.JSONDecodeError, KeyError):
            source_files = 0
        try:
            bundle = len(json.loads(plan_out)["relevant_source_files"])
        except (json.JSONDecodeError, KeyError):
            bundle = 0
        reduction = f"{(1 - bundle / source_files) * 100:.0f}%" if source_files else "n/a"
        print(f"{label:<12} {inspect_s:>7}s {verify_s:>7}s {plan_s:>7}s "
              f"{source_files:>9} {bundle:>7} {reduction:>9}")
        rows.append((label, inspect_s, verify_s, plan_s, source_files, bundle))
    print("\n'bundle' = files the feature context asks an agent to read.")
    print("'reduction' = 1 - bundle/source files (a reading-list reduction, not a time saving).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
