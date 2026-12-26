"""使用自编 Verilog 样例验证计数器评测流程。"""

from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from grade_counter import grade_counter


SAMPLES = Path(__file__).resolve().parents[1] / "exercises" / "counter"
CASE_IDS = ["initial_reset", "increment", "async_reset", "count_to_max", "wraparound"]


class GradeCounterTests(unittest.TestCase):
    def assert_grade(self, source, *, status, score, failures):
        report = grade_counter(SAMPLES / source)
        self.assertEqual(report.status, status, report.diagnostics)
        self.assertEqual(report.score, score)
        self.assertEqual(report.max_score, 100)
        self.assertEqual([case.case_id for case in report.tests], CASE_IDS)

        observed_failures = []
        for case in report.tests:
            self.assertEqual(case.points, case.max_points if case.passed else 0)
            if not case.passed:
                observed_failures.append(
                    (case.case_id, case.time_ns, case.expected, case.actual)
                )
        self.assertEqual(observed_failures, failures)

    def test_correct_counter_passes_all_cases(self):
        self.assert_grade("correct.v", status="passed", score=100, failures=[])

    def test_alternative_correct_counter_passes_all_cases(self):
        self.assert_grade("correct_alternative.v", status="passed", score=100, failures=[])

    def test_synchronous_reset_fails_only_async_reset(self):
        self.assert_grade(
            "sync_reset.v",
            status="functional_failure",
            score=70,
            failures=[("async_reset", 18, "0000", "0001")],
        )

    def test_saturating_counter_fails_only_wraparound(self):
        self.assert_grade(
            "saturating_counter.v",
            status="functional_failure",
            score=80,
            failures=[("wraparound", 186, "0000", "1111")],
        )

    def test_syntax_error_reports_compile_error_without_score(self):
        with TemporaryDirectory(prefix="counter-syntax-test-") as directory:
            source = Path(directory) / "invalid.v"
            source.write_text("module counter; invalid ? expression; endmodule\n", encoding="ascii")
            report = grade_counter(source)

        self.assertEqual(report.status, "compile_error", report.diagnostics)
        self.assertEqual(report.stage, "compile")
        self.assertTrue(report.exit_code, report.diagnostics)
        self.assertIn("submission.v:", report.diagnostics)
        self.assertIsNone(report.score)
        self.assertEqual(report.tests, [])

    def test_compiler_timeout_reports_service_error_without_score(self):
        timeout = TimeoutExpired("iverilog.exe", 15)
        with patch("grade_counter.run_icarus", side_effect=timeout):
            report = grade_counter(SAMPLES / "correct.v")

        self.assertEqual(report.status, "service_error")
        self.assertEqual(report.stage, "compile")
        self.assertIsNone(report.score)
        self.assertEqual(report.tests, [])
