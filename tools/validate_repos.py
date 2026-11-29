"""Run AILDV discovery against a set of real repositories and print a summary.

Usage: python tools/validate_repos.py [repo ...]

Read-only: runs `inspect`, `verify`, and `env` with --json and prints a compact
summary. Raw JSON is written to a temp directory for inspection. No repository
code is executed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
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


def run(args: list[str]) -> tuple[int, dict | None, str]:
    completed = subprocess.run(
        [AILDV, *args], capture_output=True, text=True, errors="replace",
        timeout=300, check=False,
    )
    payload = None
    if completed.stdout.strip():
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError:
            payload = None
    return completed.returncode, payload, completed.stderr.strip()


def main(argv: list[str]) -> int:
    wanted = argv or list(REPOS)
    outdir = Path(tempfile.gettempdir()) / "aildv-validation"
    outdir.mkdir(parents=True, exist_ok=True)

    for label in wanted:
        path = REPOS[label]
        print("=" * 72)
        print(f"{label}: {path}")

        code, inspect, err = run(["inspect", path, "--json"])
        if inspect is None:
            print(f"  inspect FAILED (exit {code}): {err[:200]}")
            continue
        (outdir / f"{label.replace('+', '_')}-inspect.json").write_text(
            json.dumps(inspect, indent=2), encoding="utf-8")
        primary = inspect["classification"]["primary_project"]
        print(f"  languages      : {', '.join(inspect['languages']) or '(none)'}")
        print(f"  build tools    : {', '.join(inspect['build_tools']) or '(none)'}")
        print(f"  infrastructure : {', '.join(inspect['infrastructure']) or '(none)'}")
        print(f"  test tooling   : {', '.join(inspect['test_tools']) or '(none)'}")
        print(f"  primary        : {primary['path'] if primary else 'NOT DETERMINED'}"
              f" ({', '.join(primary['languages']) if primary else '-'})")
        print(f"  files scanned  : {inspect['files_scanned']}"
              f"{' (TRUNCATED)' if inspect['truncated'] else ''}")

        code, verify, err = run(["verify", path, "--json"])
        if verify is None:
            print(f"  verify FAILED (exit {code}): {err[:200]}")
        else:
            (outdir / f"{label.replace('+', '_')}-verify.json").write_text(
                json.dumps(verify, indent=2), encoding="utf-8")
            print(f"  verification steps ({len(verify['steps'])}):")
            for step in verify["steps"]:
                reason = (step.get("reason") or "")[:60]
                print(f"    [{step['status']:>18}] {step.get('category', '?'):>14} "
                      f"{step['name']}: {' '.join(step['argv'])[:60]} {reason}")

        code, env, err = run(["env", path, "--json"])
        if env is not None:
            (outdir / f"{label.replace('+', '_')}-env.json").write_text(
                json.dumps(env, indent=2), encoding="utf-8")
            print(f"  interpreter    : {env['interpreter']['source']}")
            print(f"  env blocked    : {len(env['blocked'])} item(s)")
            for item in env["blocked"][:4]:
                print(f"    - {item}")

    print("=" * 72)
    print(f"raw JSON written to {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
