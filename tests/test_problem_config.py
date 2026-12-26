"""验证教师题目配置的读取与错误检查。"""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from backend.problems.config import load_problem_config


COUNTER_CONFIG = Path(__file__).resolve().parents[1] / "exercises" / "counter" / "problem.json"


class ProblemConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="problem-config-test-")
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        problem_dir = self.workspace / "counter"
        problem_dir.mkdir()
        self.config_path = problem_dir / "problem.json"
        self.data = json.loads(COUNTER_CONFIG.read_text(encoding="utf-8"))
        testbench_name = self.data["testbench"]
        shutil.copyfile(COUNTER_CONFIG.parent / testbench_name, problem_dir / testbench_name)

    def load_config(self):
        self.config_path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        return load_problem_config(self.config_path)

    def test_reads_version_examples_and_scores(self):
        problem = self.load_config()
        self.assertEqual((problem.problem_id, problem.version), ("counter", 1))
        self.assertEqual(problem.testbench_top, "counter_tb")
        self.assertEqual(problem.testbench, self.config_path.parent.resolve() / "counter_tb.v")
        self.assertEqual(len(problem.examples), 2)
        self.assertEqual(problem.points_by_case["async_reset"], 30)
        self.assertEqual(sum(problem.points_by_case.values()), 100)

    def test_rejects_duplicate_case_ids(self):
        self.data["rubric"].append(self.data["rubric"][0])
        with self.assertRaisesRegex(ValueError, "重复"):
            self.load_config()

    def test_rejects_invalid_points(self):
        for points in (0, -1, True):
            with self.subTest(points=points):
                self.data["rubric"][0]["points"] = points
                with self.assertRaisesRegex(ValueError, "points"):
                    self.load_config()

    def test_rejects_testbench_outside_problem_directory(self):
        outside = self.workspace / "outside.v"
        outside.write_text("module outside; endmodule\n", encoding="ascii")
        self.data["testbench"] = "../outside.v"
        with self.assertRaisesRegex(ValueError, "题目目录"):
            self.load_config()
