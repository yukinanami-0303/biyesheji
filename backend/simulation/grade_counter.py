"""保留计数器专用入口，使用同一套通用评测流程。"""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from backend.problems.config import ProblemConfig, load_problem_config

from . import grader
from .grader import GradeReport, TestResult


COUNTER_CONFIG_PATH = Path(__file__).resolve().parents[2] / "exercises" / "counter" / "problem.json"


def parse_test_results(output: str, points_by_case: dict[str, int] | None = None) -> list[TestResult]:
    if points_by_case is None:
        points_by_case = load_problem_config(COUNTER_CONFIG_PATH).points_by_case
    return grader.parse_test_results(output, points_by_case)


def grade_counter(submission: Path, *, problem: ProblemConfig | None = None) -> GradeReport:
    if problem is None:
        try:
            problem = load_problem_config(COUNTER_CONFIG_PATH)
        except (OSError, ValueError) as error:
            return GradeReport(status="service_error", stage="setup", diagnostics=str(error))
    return grader.grade_submission(submission, problem=problem)


def main() -> None:
    parser = argparse.ArgumentParser(description="在本地评测自行编写的 Verilog 计数器。")
    parser.add_argument("submission", type=Path, help="计数器 Verilog 源文件的路径")
    args = parser.parse_args()
    if not args.submission.is_file():
        parser.error(f"找不到源文件 {args.submission}")
    print(json.dumps(asdict(grade_counter(args.submission)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
