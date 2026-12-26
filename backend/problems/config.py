"""从本地 JSON 读取题目、公开样例和评分规则。"""

from dataclasses import dataclass
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class PublicExample:
    stimulus: str
    expected: str


@dataclass(frozen=True)
class RubricItem:
    case_id: str
    description: str
    points: int


@dataclass(frozen=True)
class ProblemConfig:
    problem_id: str
    version: int
    title: str
    requirements: str
    examples: tuple[PublicExample, ...]
    rubric: tuple[RubricItem, ...]
    testbench: Path
    testbench_top: str
    module_name: str | None = None

    @property
    def points_by_case(self) -> dict[str, int]:
        return {item.case_id: item.points for item in self.rubric}


def _required_text(data: dict, key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} 必须是非空字符串")
    return value.strip()


def _required_records(data: dict, key: str) -> list[dict]:
    records = data.get(key)
    if not isinstance(records, list) or not records or not all(isinstance(item, dict) for item in records):
        raise ValueError(f"{key} 必须是非空的对象列表")
    return records


def load_problem_config(path: Path) -> ProblemConfig:
    """读取一个题目版本，并校验评测所需字段。"""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("题目配置必须是 JSON 对象")

    version = data.get("version")
    if type(version) is not int or version < 1:
        raise ValueError("version 必须是正整数")

    relative_testbench = Path(_required_text(data, "testbench"))
    directory = path.parent.resolve()
    testbench = (directory / relative_testbench).resolve()
    if relative_testbench.anchor or not testbench.is_relative_to(directory) or not testbench.is_file():
        raise ValueError("testbench 必须指向题目目录中的文件")
    testbench_top = _required_text(data, "testbench_top")
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", testbench_top):
        raise ValueError("testbench_top 必须是有效的 Verilog 模块名")
    module_name = _required_text(data, "module_name") if "module_name" in data else None
    if module_name is not None and not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", module_name):
        raise ValueError("module_name 必须是有效的 Verilog 模块名")

    examples = tuple(
        PublicExample(_required_text(example, "stimulus"), _required_text(example, "expected"))
        for example in _required_records(data, "examples")
    )
    rubric = []
    seen_cases = set()
    for item in _required_records(data, "rubric"):
        case_id = _required_text(item, "case_id")
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", case_id) or case_id in seen_cases:
            raise ValueError(f"测试点编号无效或重复：{case_id}")
        points = item.get("points")
        if type(points) is not int or points < 1:
            raise ValueError(f"{case_id} 的 points 必须是正整数")
        rubric.append(RubricItem(case_id, _required_text(item, "description"), points))
        seen_cases.add(case_id)

    return ProblemConfig(
        problem_id=_required_text(data, "id"),
        version=version,
        title=_required_text(data, "title"),
        requirements=_required_text(data, "requirements"),
        examples=examples,
        rubric=tuple(rubric),
        testbench=testbench,
        testbench_top=testbench_top,
        module_name=module_name,
    )
