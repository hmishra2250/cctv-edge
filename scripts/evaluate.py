"""Run local CCTV core or optional integration checks with structured evidence."""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_TESTS = frozenset({"event-summary.test.ts"})


def commands(track, python_only=False):
    if track == "integration":
        if python_only:
            raise ValueError("The integration contract tests require Node.js")
        return [
            (
                "summary-contract",
                ["node", "--experimental-strip-types", "--test", "lib/event-summary.test.ts"],
                ROOT / "apps/web",
            )
        ]
    if track != "core":
        raise ValueError("Unknown evaluation track")
    steps = [
        (label, [sys.executable, "-m", "unittest", "discover", "-s", folder], ROOT)
        for label, folder in [
            ("planning-recording-events", "scripts"),
            ("configuration-guards", "tests"),
            ("portable-frigate-harness", "scripts/frigate-smoke"),
        ]
    ]
    if not python_only:
        files = sorted(
            f"lib/{p.name}" for p in (ROOT / "apps/web/lib").glob("*.test.ts") if p.name not in INTEGRATION_TESTS
        )
        if not files:
            raise ValueError("No core web tests discovered")
        steps += [
            ("web-core", ["node", "--experimental-strip-types", "--test", *files], ROOT / "apps/web"),
            ("web-typecheck", ["npm", "run", "typecheck"], ROOT / "apps/web"),
            ("web-lint", ["npm", "run", "lint"], ROOT / "apps/web"),
        ]
    return steps


def evaluate(track, output, *, python_only=False, timeout=180):
    plan = commands(track, python_only)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report: dict = {
        "track": track,
        "scope": "python-only" if python_only else "full",
        "kind": "offline-software-checks",
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "llm_enabled": False,
        "results": [],
        "status": "running",
    }
    env = dict(os.environ, EDGE_LOCAL_SUMMARY="false", NEXT_TELEMETRY_DISABLED="1")
    for label, command, cwd in plan:
        started = time.monotonic()
        record: dict = {
            "check": label,
            "command": [Path(command[0]).name, *command[1:]],
            "cwd": str(cwd.relative_to(ROOT)) or ".",
            "log": f"{label}.log",
        }
        with (output / record["log"]).open("w") as log:
            try:
                result = subprocess.run(
                    command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=False
                )
                record.update(status="passed" if result.returncode == 0 else "failed", exit_code=result.returncode)
            except subprocess.TimeoutExpired:
                record.update(status="timeout", exit_code=None)
            except OSError as exc:
                record.update(status="unavailable", exit_code=None, error=type(exc).__name__)
        record["elapsed_s"] = round(time.monotonic() - started, 3)
        report["results"].append(record)
        if record["status"] != "passed":
            report["status"] = "failed"
        elif len(report["results"]) == len(plan) and report["status"] == "running":
            report["status"] = "passed"
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"{label} {record['status']}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", choices=("core", "integration"), default="core")
    parser.add_argument("--output", type=Path, required=True, help="New local evidence directory")
    parser.add_argument("--python-only", action="store_true", help="Run only the core Python checks")
    parser.add_argument("--timeout", type=float, default=180, help="Seconds per subprocess")
    args = parser.parse_args()
    if not 0 < args.timeout < float("inf"):
        parser.error("Timeout must be positive and finite")
    try:
        report = evaluate(args.track, args.output, python_only=args.python_only, timeout=args.timeout)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
