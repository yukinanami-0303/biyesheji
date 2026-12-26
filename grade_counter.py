"""保留计数器评分命令及已有的 Python 调用入口。"""

from backend.simulation.grade_counter import (
    GradeReport,
    TestResult,
    grade_counter,
    main,
    parse_test_results,
)

__all__ = ["GradeReport", "TestResult", "grade_counter", "main", "parse_test_results"]


if __name__ == "__main__":
    main()
