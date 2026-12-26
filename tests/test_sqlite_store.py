"""验证 SQLite 记录、题目版本和命令行查询。"""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from backend.problems.config import load_problem_config
from backend.storage.sqlite_store import get_assessment, save_assessment


ROOT = Path(__file__).resolve().parents[1]
MUX = ROOT / "exercises" / "mux2"


class AssessmentStorageTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / "local_data" / "assessments.sqlite3"
        self.problem = load_problem_config(MUX / "problem.json")
        self.testbench = self.problem.testbench.read_bytes().decode("utf-8")

    def save(self, problem, *, testbench):
        return save_assessment(
            self.database, problem=problem, testbench_source=testbench,
            source_name="submission.v", source="// 学生提交\r\n", report={"score": 50},
        )

    def test_submissions_can_share_a_problem_version(self):
        first = self.save(self.problem, testbench=self.testbench)
        second = self.save(self.problem, testbench=self.testbench)
        self.assertNotEqual(first, second)
        first_record = get_assessment(self.database, first)
        second_record = get_assessment(self.database, second)
        self.assertEqual(first_record["problem"], second_record["problem"])
        self.assertEqual(first_record["source"], "// 学生提交\r\n")
        self.assertEqual(first_record["assessment"], {"score": 50})

    def test_existing_problem_version_rejects_changes_to_config_or_testbench(self):
        first = self.save(self.problem, testbench=self.testbench)
        original = get_assessment(self.database, first)
        changed = replace(self.problem, title="新题面")
        with self.assertRaisesRegex(ValueError, "请增加 version"):
            self.save(changed, testbench=self.testbench)
        with self.assertRaisesRegex(ValueError, "请增加 version"):
            self.save(self.problem, testbench=self.testbench + "\n// 新测试")
        new = self.save(replace(changed, version=changed.version + 1), testbench=self.testbench)
        self.assertEqual(new, first + 1)
        self.assertEqual(get_assessment(self.database, first), original)
        self.assertEqual(get_assessment(self.database, new)["problem"]["title"], "新题面")

    def test_read_does_not_create_a_missing_database(self):
        with self.assertRaises(FileNotFoundError):
            get_assessment(self.database, 1)
        self.assertFalse(self.database.exists())
        first = self.save(self.problem, testbench=self.testbench)
        self.assertIsNone(get_assessment(self.database, first + 1))

    def test_cli_round_trip_preserves_real_simulation_evidence(self):
        submission = MUX / "ignore_select.v"
        graded = self.run_cli(
            "assess_submission.py", "--problem", str(MUX / "problem.json"), str(submission),
            "--database", str(self.database),
        )
        submission_id = graded.pop("submission_id")
        record = self.run_cli("assessment_history.py", "--database", str(self.database), str(submission_id))
        self.assertEqual(record["submission_id"], submission_id)
        self.assertEqual(record["source"], submission.read_bytes().decode("utf-8"))
        self.assertEqual(record["problem"]["version"], self.problem.version)
        self.assertEqual(record["problem"]["testbench_source"], self.testbench)
        report = record["assessment"]
        self.assertEqual(report, graded)
        self.assertEqual(report["status"], "functional_failure")
        self.assertEqual(report["score"], 50)
        self.assertEqual(
            [case["case_id"] for case in report["tests"] if not case["passed"]],
            ["select_b_high", "select_b_low"],
        )

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", *args], cwd=ROOT,
            capture_output=True, encoding="utf-8", timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)
