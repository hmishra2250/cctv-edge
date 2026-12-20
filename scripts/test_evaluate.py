"""Evaluation routing and failure evidence tests with no services or subprocesses."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluate import commands, evaluate


class EvaluationTests(unittest.TestCase):
    def test_core_has_no_summary_contract_and_covers_existing_suites(self):
        core = commands("core")
        self.assertEqual(len(core), 6)
        tests = next(cmd for label, cmd, _ in core if label == "web-core")
        self.assertIn("lib/cameras.test.ts", tests)
        self.assertNotIn("lib/event-summary.test.ts", tests)
        integration = commands("integration")
        self.assertEqual(len(integration), 1)
        self.assertIn("lib/event-summary.test.ts", integration[0][1])
        with self.assertRaises(ValueError):
            commands("integration", python_only=True)

    def test_failure_cannot_be_hidden_by_later_success_and_llm_stays_off(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "evidence"
            responses = [subprocess.CompletedProcess([], code) for code in (1, 0, 0)]
            with patch("evaluate.subprocess.run", side_effect=responses) as run:
                report = evaluate("core", output, python_only=True)
            self.assertEqual(report["status"], "failed")
            self.assertEqual(len(report["results"]), 3)
            self.assertEqual(report, json.loads((output / "report.json").read_text()))
            self.assertEqual(report["scope"], "python-only")
            for call in run.call_args_list:
                self.assertEqual(call.kwargs["env"]["EDGE_LOCAL_SUMMARY"], "false")
                self.assertFalse(call.kwargs["check"])
            with self.assertRaises(FileExistsError):
                evaluate("core", output, python_only=True)

    def test_timeout_and_missing_tool_have_explicit_failed_evidence(self):
        for error, state in (
            (subprocess.TimeoutExpired("node", 1), "timeout"),
            (FileNotFoundError("node"), "unavailable"),
        ):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as folder:
                with patch("evaluate.subprocess.run", side_effect=error):
                    report = evaluate("integration", Path(folder) / "trial")
                self.assertEqual(report["status"], "failed")
                self.assertEqual(report["results"][0]["status"], state)

    def test_interrupted_suite_does_not_claim_success(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "trial"
            outcomes = [subprocess.CompletedProcess([], 0), KeyboardInterrupt()]
            with patch("evaluate.subprocess.run", side_effect=outcomes), self.assertRaises(KeyboardInterrupt):
                evaluate("core", output, python_only=True)
            self.assertEqual(json.loads((output / "report.json").read_text())["status"], "running")
