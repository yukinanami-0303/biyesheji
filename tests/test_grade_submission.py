"""验证多个题目共用编译仿真与判分提示词入口。"""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from backend.problems.config import load_problem_config
from backend.simulation.grader import grade_submission, parse_test_results


ROOT = Path(__file__).resolve().parents[1]
MUX = ROOT / "exercises" / "mux2"
COUNTER = ROOT / "exercises" / "counter"


class GradeSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.problem = load_problem_config(MUX / "problem.json")

    def test_correct_selector_passes_all_one_bit_tests(self):
        report = grade_submission(MUX / "correct.v", problem=self.problem)
        self.assertEqual(report.status, "passed", report.diagnostics)
        self.assertEqual((report.score, report.max_score, len(report.tests)), (100, 100, 6))
        self.assertTrue(all(len(case.actual) == 1 for case in report.tests))

    def test_ignoring_select_fails_the_two_select_b_cases(self):
        report = grade_submission(MUX / "ignore_select.v", problem=self.problem)
        self.assertEqual(report.status, "functional_failure", report.diagnostics)
        self.assertEqual((report.score, report.max_score), (50, 100))
        self.assertEqual(
            [(case.case_id, case.time_ns, case.expected, case.actual) for case in report.tests if not case.passed],
            [("select_b_high", 3, "1", "0"), ("select_b_low", 4, "0", "1")],
        )

    def test_width_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "位宽不匹配"):
            parse_test_results("RESULT|select_b_high|3|1|0001", {"select_b_high": 25})

    def test_missing_expected_student_module_is_a_compile_error(self):
        report = grade_submission(COUNTER / "correct.v", problem=self.problem)
        self.assertEqual(report.status, "compile_error", report.diagnostics)
        self.assertIn("Unknown module type: mux2", report.diagnostics)
        self.assertIsNone(report.score)

    def test_missing_testbench_helper_is_a_service_error(self):
        with TemporaryDirectory(prefix="mux-testbench-") as directory:
            path = Path(directory) / "broken_tb.v"
            path.write_text(
                "module mux2_tb; missing_teacher_helper helper(); endmodule\n",
                encoding="ascii",
            )
            report = grade_submission(MUX / "correct.v", problem=replace(self.problem, testbench=path))
        self.assertEqual(report.status, "service_error", report.diagnostics)
        self.assertIn("Unknown module type: missing_teacher_helper", report.diagnostics)
        self.assertIsNone(report.score)

    def test_common_cli_uses_the_selected_problem_for_grading_and_prompts(self):
        command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "assess_submission.py"), "--problem"]
        counter_run = subprocess.run(
            [*command, str(COUNTER / "problem.json"), str(COUNTER / "sync_reset.v")],
            cwd=ROOT, capture_output=True, encoding="utf-8", check=True, timeout=40,
        )
        report = json.loads(counter_run.stdout)
        self.assertEqual((report["problem_id"], report["score"]), ("counter", 70))

        mux_run = subprocess.run(
            [*command, str(MUX / "problem.json"), str(MUX / "ignore_select.v"), "--grading-prompt"],
            cwd=ROOT, capture_output=True, encoding="utf-8", check=True, timeout=40,
        )
        data = json.loads(mux_run.stdout.split("\n\n输入数据\n", 1)[1])
        self.assertEqual(data["problem"]["id"], "mux2")
        self.assertEqual(
            [case["case_id"] for case in data["evidence"] if not case["passed"]],
            ["select_b_high", "select_b_low"],
        )
