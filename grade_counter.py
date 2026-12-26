"""对本地编写的计数器样例执行编译、仿真和功能评分。"""

import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from icarus_tools import run_icarus


TESTBENCH = Path(__file__).resolve().parent / "exercises" / "counter" / "counter_tb.v"
# 演示分值，正式评分细则可确定后再替换。
POINTS = {
    "initial_reset": 15,
    "increment": 15,
    "async_reset": 30,
    "count_to_max": 20,
    "wraparound": 20,
}
RESULT_LINE = re.compile(r"RESULT\|([a-z_]+)\|([0-9]+)\|([01]{4})\|([01xz]{4})")
SOURCE_ERROR = re.compile(
    r"^submission\.v:\d+:[ \t]*(?:syntax error|error:)"
    r"|^counter_tb\.v:\d+:[ \t]*error: "
    r"(?:Unknown module type: counter|port .+ is not a port of dut\.)$",
    re.MULTILINE,
)


@dataclass
class TestResult:
    case_id: str
    time_ns: int
    expected: str
    actual: str
    passed: bool
    points: int
    max_points: int


@dataclass
class GradeReport:
    status: str
    score: int | None = None
    max_score: int = sum(POINTS.values())
    tests: list[TestResult] = field(default_factory=list)
    stage: str | None = None
    exit_code: int | None = None
    diagnostics: str = ""


def parse_test_results(output: str) -> list[TestResult]:
    tests = {}
    for line in output.splitlines():
        if not line.startswith("RESULT|"):
            continue
        match = RESULT_LINE.fullmatch(line)
        if match is None:
            raise ValueError(f"仿真结果格式错误：{line}")
        case_id, time_ns, expected, actual = match.groups()
        if case_id not in POINTS or case_id in tests:
            raise ValueError(f"测试点未知或重复：{case_id}")
        passed = expected == actual
        tests[case_id] = TestResult(
            case_id=case_id,
            time_ns=int(time_ns),
            expected=expected,
            actual=actual,
            passed=passed,
            points=POINTS[case_id] if passed else 0,
            max_points=POINTS[case_id],
        )

    missing = POINTS.keys() - tests.keys()
    if missing:
        raise ValueError(f"仿真结果缺少测试点：{', '.join(sorted(missing))}")
    return [tests[case_id] for case_id in POINTS]


def grade_counter(submission: Path) -> GradeReport:
    stage = "setup"
    try:
        with TemporaryDirectory(prefix="grade-counter-") as directory:
            work = Path(directory)
            shutil.copyfile(submission, work / "submission.v")
            shutil.copyfile(TESTBENCH, work / "counter_tb.v")

            stage = "compile"
            compilation = run_icarus(
                "iverilog.exe", "-g2005", "-s", "counter_tb", "-o", "counter.vvp",
                "submission.v", "counter_tb.v", cwd=work,
            )
            if compilation.returncode != 0:
                # 只将已识别的源码和模块接口诊断归为编译错误。
                status = (
                    "compile_error"
                    if 0 < compilation.returncode < 256 and SOURCE_ERROR.search(compilation.stderr)
                    else "service_error"
                )
                return GradeReport(
                    status=status,
                    stage=stage,
                    exit_code=compilation.returncode,
                    diagnostics=compilation.stderr.strip() or compilation.stdout.strip(),
                )

            artifact = work / "counter.vvp"
            if not artifact.is_file() or artifact.stat().st_size == 0:
                return GradeReport(
                    status="service_error",
                    stage=stage,
                    exit_code=compilation.returncode,
                    diagnostics="编译器未生成有效的仿真文件。",
                )

            stage = "simulate"
            simulation = run_icarus("vvp.exe", "counter.vvp", cwd=work)
            if simulation.returncode != 0:
                return GradeReport(
                    status="service_error",
                    stage=stage,
                    exit_code=simulation.returncode,
                    diagnostics=simulation.stderr.strip() or simulation.stdout.strip(),
                )

            stage = "parse_results"
            tests = parse_test_results(simulation.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        return GradeReport(status="service_error", stage=stage, diagnostics=str(error))

    return GradeReport(
        status="passed" if all(test.passed for test in tests) else "functional_failure",
        score=sum(test.points for test in tests),
        tests=tests,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="在本地评测自行编写的 Verilog 计数器。")
    parser.add_argument("submission", type=Path, help="计数器 Verilog 源文件的路径")
    args = parser.parse_args()
    if not args.submission.is_file():
        parser.error(f"找不到源文件 {args.submission}")
    print(json.dumps(asdict(grade_counter(args.submission)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
