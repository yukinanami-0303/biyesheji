"""按题目配置评测 Verilog 作业，并支持本地提示词与在线模型判分。"""

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.model_feedback.model_grading import build_grading_prompt, validate_grading_response
from backend.model_feedback.model_prompts import SimulationObservation, build_prompt_pair
from backend.model_feedback.zhipu_client import (
    API_KEY_ENV,
    FREE_MODELS,
    MODEL,
    ModelRequestError,
    request_grade,
)
from backend.problems.config import ProblemConfig, load_problem_config
from backend.simulation.grader import GradeReport, grade_submission


def main(*, default_problem: Path | None = None, experiment_by_default: bool = False) -> None:
    parser = argparse.ArgumentParser(description="按题目配置进行本地 Verilog 评测。")
    parser.add_argument("submission", type=Path, help="本地自编的 UTF-8 Verilog 源文件")
    parser.add_argument(
        "--problem", type=Path, default=default_problem, required=default_problem is None,
        help="题目的 problem.json 路径",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--experiment-prompts", action="store_true", help="生成有无仿真摘要的两组提示词")
    mode.add_argument("--grading-prompt", action="store_true", help="生成分项判分提示词")
    mode.add_argument("--model-response", type=Path, help="读取 JSON 文件校验模型判分建议")
    mode.add_argument("--call-model", action="store_true", help="向智谱发送一次分项判分请求")
    parser.add_argument("--model", choices=FREE_MODELS, help=f"在线判分模型，默认 {MODEL}")
    args = parser.parse_args()
    if args.model is not None and not args.call_model:
        parser.error("--model 需要与 --call-model 一起使用")
    if not args.submission.is_file():
        parser.error(f"找不到源文件 {args.submission}")

    api_key = os.environ.get(API_KEY_ENV, "").strip() if args.call_model else None
    if args.call_model and not api_key:
        parser.error(f"请先在当前终端设置 {API_KEY_ENV} 环境变量")

    try:
        problem = load_problem_config(args.problem)
        if (
            args.call_model or args.grading_prompt or args.model_response
            or args.experiment_prompts or experiment_by_default
        ):
            output = _model_output(
                args.submission, problem,
                grading_prompt=args.grading_prompt, model_response=args.model_response,
                api_key=api_key, model=args.model or MODEL,
            )
        else:
            report = grade_submission(args.submission, problem=problem)
            output = json.dumps(
                {"problem_id": problem.problem_id, "problem_version": problem.version, **asdict(report)},
                ensure_ascii=False, indent=2,
            )
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(output)


def _model_output(
    submission: Path,
    problem: ProblemConfig,
    *,
    grading_prompt: bool,
    model_response: Path | None,
    api_key: str | None,
    model: str,
) -> str:
    source_bytes = submission.read_bytes()
    source = source_bytes.decode("utf-8-sig")
    # 让仿真和提示词使用同一份源码。
    with TemporaryDirectory(prefix="verilog-prompt-") as directory:
        snapshot = Path(directory) / "submission.v"
        snapshot.write_bytes(source_bytes)
        report = grade_submission(snapshot, problem=problem)

    if report.status not in {"passed", "functional_failure"}:
        if api_key is not None:
            return _online_output(problem, report, model, {"status": "skipped", "suggestion": None})
        message = f"题目 {problem.problem_id} 的评测状态为 {report.status}"
        if report.diagnostics:
            message += f"\n{report.diagnostics}"
        raise ValueError(message)

    evidence: list[SimulationObservation] = [
        {
            "case_id": test.case_id,
            "time_ns": test.time_ns,
            "expected": test.expected,
            "actual": test.actual,
            "passed": test.passed,
        }
        for test in report.tests
    ]
    if api_key is not None:
        feedback = _request_model_feedback(problem, source, evidence, api_key=api_key, model=model)
        return _online_output(problem, report, model, feedback)
    if grading_prompt:
        return build_grading_prompt(problem=problem, source=source, evidence=evidence)
    if model_response is not None:
        response = model_response.read_text(encoding="utf-8-sig")
        suggestion = validate_grading_response(
            response, problem=problem, evidence=evidence, source=source,
        )
        return json.dumps(asdict(suggestion), ensure_ascii=False, indent=2)

    examples = "\n".join(
        f"- 操作：{example.stimulus} 预期：{example.expected}" for example in problem.examples
    )
    rubric = "\n".join(f"- {item.description}（{item.points} 分）" for item in problem.rubric)
    requirements = f"{problem.title}\n{problem.requirements}\n\n公开样例\n{examples}\n\n采分规则\n{rubric}"
    prompts = build_prompt_pair(requirements=requirements, source=source, evidence=evidence)
    return json.dumps(prompts, ensure_ascii=False, indent=2)


def _request_model_feedback(
    problem: ProblemConfig,
    source: str,
    evidence: list[SimulationObservation],
    *,
    api_key: str,
    model: str,
) -> dict:
    try:
        prompt = build_grading_prompt(problem=problem, source=source, evidence=evidence)
        reply = request_grade(prompt, api_key=api_key, model=model)
    except (ModelRequestError, ValueError) as error:
        return {"status": "service_error", "suggestion": None, "diagnostics": str(error)}

    try:
        suggestion = validate_grading_response(
            reply.content, problem=problem, evidence=evidence, source=source,
        )
    except ValueError as error:
        return {
            "status": "invalid_response", "suggestion": None, "usage": reply.usage,
            "diagnostics": str(error),
        }
    return {"status": "validated", "usage": reply.usage, "suggestion": asdict(suggestion)}


def _online_output(problem: ProblemConfig, report: GradeReport, model: str, feedback: dict) -> str:
    return json.dumps(
        {
            "problem_id": problem.problem_id,
            "problem_version": problem.version,
            **asdict(report),
            "model_feedback": {"model": model, **feedback},
        },
        ensure_ascii=False, indent=2,
    )


if __name__ == "__main__":
    main()
