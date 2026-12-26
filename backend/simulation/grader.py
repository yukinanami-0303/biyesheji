"""按题目提供的 Testbench 和分值执行 Verilog 编译、仿真与功能评分。"""

from dataclasses import dataclass, field
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from backend.problems.config import ProblemConfig

from .icarus_tools import run_icarus


RESULT_LINE = re.compile(r"RESULT\|([a-z_][a-z0-9_]*)\|([0-9]+)\|([01]+)\|([01xz]+)")
SOURCE_ERROR = re.compile(
    r"^submission\.v:\d+:[ \t]*(?:syntax error|error:)"
    r"|^testbench\.v:\d+:[ \t]*error: port .+ is not a port of dut\.$",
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
    max_score: int = 0
    tests: list[TestResult] = field(default_factory=list)
    stage: str | None = None
    exit_code: int | None = None
    diagnostics: str = ""


def parse_test_results(output: str, points_by_case: dict[str, int]) -> list[TestResult]:
    tests = {}
    for line in output.splitlines():
        if not line.startswith("RESULT|"):
            continue
        match = RESULT_LINE.fullmatch(line)
        if match is None:
            raise ValueError(f"仿真结果格式错误：{line}")
        case_id, time_ns, expected, actual = match.groups()
        if case_id not in points_by_case or case_id in tests:
            raise ValueError(f"测试点未知或重复：{case_id}")
        if len(expected) != len(actual):
            raise ValueError(f"仿真结果位宽不匹配：{case_id}")
        passed = expected == actual
        tests[case_id] = TestResult(
            case_id=case_id,
            time_ns=int(time_ns),
            expected=expected,
            actual=actual,
            passed=passed,
            points=points_by_case[case_id] if passed else 0,
            max_points=points_by_case[case_id],
        )

    missing = points_by_case.keys() - tests.keys()
    if missing:
        raise ValueError(f"仿真结果缺少测试点：{', '.join(sorted(missing))}")
    return [tests[case_id] for case_id in points_by_case]


def _is_submission_error(compilation: subprocess.CompletedProcess[str], problem: ProblemConfig) -> bool:
    if not 0 < compilation.returncode < 256:
        return False
    if SOURCE_ERROR.search(compilation.stderr):
        return True
    if problem.module_name is None:
        return False
    module_name = re.escape(problem.module_name)
    return bool(re.search(
        rf"^testbench\.v:\d+:[ \t]*error: Unknown module type: {module_name}$",
        compilation.stderr,
        re.MULTILINE,
    ))


def grade_submission(submission: Path, *, problem: ProblemConfig) -> GradeReport:
    stage = "setup"
    points_by_case = problem.points_by_case
    max_score = sum(points_by_case.values())
    try:
        with TemporaryDirectory(prefix="verilog-grade-") as directory:
            work = Path(directory)
            shutil.copyfile(submission, work / "submission.v")
            shutil.copyfile(problem.testbench, work / "testbench.v")

            stage = "compile"
            compilation = run_icarus(
                "iverilog.exe", "-g2005", "-s", problem.testbench_top, "-o", "simulation.vvp",
                "submission.v", "testbench.v", cwd=work,
            )
            if compilation.returncode != 0:
                # 只将已识别的源码和模块接口诊断归为编译错误。
                status = "compile_error" if _is_submission_error(compilation, problem) else "service_error"
                return GradeReport(
                    status=status,
                    max_score=max_score,
                    stage=stage,
                    exit_code=compilation.returncode,
                    diagnostics=compilation.stderr.strip() or compilation.stdout.strip(),
                )

            artifact = work / "simulation.vvp"
            if not artifact.is_file() or artifact.stat().st_size == 0:
                return GradeReport(
                    status="service_error",
                    max_score=max_score,
                    stage=stage,
                    exit_code=compilation.returncode,
                    diagnostics="编译器未生成有效的仿真文件。",
                )

            stage = "simulate"
            simulation = run_icarus("vvp.exe", "simulation.vvp", cwd=work)
            if simulation.returncode != 0:
                return GradeReport(
                    status="service_error",
                    max_score=max_score,
                    stage=stage,
                    exit_code=simulation.returncode,
                    diagnostics=simulation.stderr.strip() or simulation.stdout.strip(),
                )

            stage = "parse_results"
            tests = parse_test_results(simulation.stdout, points_by_case)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        return GradeReport(
            status="service_error", max_score=max_score, stage=stage, diagnostics=str(error)
        )

    return GradeReport(
        status="passed" if all(test.passed for test in tests) else "functional_failure",
        score=sum(test.points for test in tests),
        max_score=max_score,
        tests=tests,
    )
