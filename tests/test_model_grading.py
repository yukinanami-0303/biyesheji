"""测试判分提示词，并使用模拟响应检查评分校验。"""

import json
from pathlib import Path
import unittest

from backend.model_feedback.model_grading import build_grading_prompt, validate_grading_response
from backend.model_feedback.model_prompts import SimulationObservation
from backend.problems.config import ProblemConfig, RubricItem


class ModelGradingTests(unittest.TestCase):
    def setUp(self):
        self.problem = ProblemConfig(
            problem_id="counter",
            version=1,
            title="异步复位计数器",
            requirements="递增并在复位有效时立即清零。",
            examples=(),
            rubric=(
                RubricItem("increment", "递增", 15),
                RubricItem("async_reset", "异步复位", 30),
            ),
            testbench=Path("counter_tb.v"),
            testbench_top="counter_tb",
        )
        self.evidence: list[SimulationObservation] = [
            {"case_id": "increment", "time_ns": 16, "expected": "0001", "actual": "0001", "passed": True},
            {"case_id": "async_reset", "time_ns": 18, "expected": "0000", "actual": "0001", "passed": False},
        ]
        self.model_items = [
            {
                "case_id": "async_reset",
                "evidence_case_id": "async_reset",
                "score": 0,
                "reason": "18 ns 时计数值仍为 0001。",
            },
            {
                "case_id": "increment",
                "evidence_case_id": "increment",
                "score": 15,
                "reason": "16 ns 时计数值符合预期。",
            },
        ]

    def validate(self, data, *, source: str | None = None):
        return validate_grading_response(
            json.dumps(data), problem=self.problem, evidence=self.evidence, source=source,
        )

    def test_prompt_includes_rubric_source_and_simulation(self):
        source = "module counter;\n\nendmodule\n"
        prompt = build_grading_prompt(problem=self.problem, source=source, evidence=self.evidence)
        instructions, payload = prompt.split("\n\n输入数据\n", 1)
        data = json.loads(payload)
        self.assertIn("evidence_case_id", instructions)
        self.assertIn('{"items":[{"case_id":"example_case"', instructions)
        self.assertEqual(data["problem"]["version"], 1)
        self.assertEqual(data["problem"]["rubric"][1], {
            "case_id": "async_reset", "description": "异步复位", "points": 30
        })
        self.assertEqual(data["source"], "1 | module counter;\n2 | \n3 | endmodule")
        self.assertEqual(data["evidence"], self.evidence)

    def test_valid_suggestion_is_totaled_in_rubric_order(self):
        result = self.validate({"items": self.model_items})
        self.assertEqual((result.suggested_score, result.max_score), (15, 45))
        self.assertEqual([item.case_id for item in result.items], ["increment", "async_reset"])
        self.assertEqual(result.items[1].reason, self.model_items[0]["reason"])
        self.assertIsNone(result.items[1].location)
        self.assertIsNone(result.items[1].location_warning)

    def test_failed_item_location_uses_the_real_source_excerpt(self):
        source = "module counter;\n\n  always @(posedge clk) begin\n  end\nendmodule\n"
        self.model_items[0]["location"] = {
            "line_start": 3, "line_end": 4, "suggestion": "在触发条件中加入复位上升沿。"
        }
        result = self.validate({"items": self.model_items}, source=source)
        item = result.items[1]
        self.assertIsNotNone(item.location)
        self.assertEqual((item.location.line_start, item.location.line_end), (3, 4))
        self.assertEqual(item.location.excerpt, "  always @(posedge clk) begin\n  end")
        self.assertEqual(item.location.suggestion, self.model_items[0]["location"]["suggestion"])
        self.assertIsNone(item.location_warning)

    def test_invalid_location_is_dropped_without_changing_the_score(self):
        for start, end in ((0, 1), (2, 1), (1, 3), (True, 1)):
            with self.subTest(start=start, end=end):
                self.model_items[0]["location"] = {
                    "line_start": start, "line_end": end, "suggestion": "修改触发条件。"
                }
                result = self.validate(
                    {"items": self.model_items}, source="module counter;\nendmodule\n"
                )
                self.assertEqual(result.suggested_score, 15)
                self.assertIsNone(result.items[1].location)
                self.assertIn("行号", result.items[1].location_warning)

    def test_passed_item_cannot_be_marked_as_an_error(self):
        self.model_items[1]["location"] = {
            "line_start": 1, "line_end": 1, "suggestion": "修改源码。"
        }
        result = self.validate({"items": self.model_items}, source="module counter; endmodule")
        self.assertEqual(result.items[0].score, 15)
        self.assertIsNone(result.items[0].location)
        self.assertIn("测试点已通过", result.items[0].location_warning)

    def test_out_of_range_or_non_integer_scores_are_rejected(self):
        for score in (-1, 31, 0.5, True):
            with self.subTest(score=score):
                self.model_items[0]["score"] = score
                with self.assertRaisesRegex(ValueError, "0 到 30"):
                    self.validate({"items": self.model_items})

    def test_unknown_or_wrong_evidence_is_rejected(self):
        for case_id in ("unknown_case", "increment"):
            with self.subTest(case_id=case_id):
                self.model_items[0]["evidence_case_id"] = case_id
                with self.assertRaisesRegex(ValueError, "证据编号"):
                    self.validate({"items": self.model_items})

    def test_score_that_conflicts_with_simulation_is_rejected(self):
        self.model_items[0]["score"] = 10
        with self.assertRaisesRegex(ValueError, "与仿真结论不一致"):
            self.validate({"items": self.model_items})

    def test_missing_or_duplicate_rubric_items_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "缺少采分点"):
            self.validate({"items": self.model_items[:1]})
        with self.assertRaisesRegex(ValueError, "编号未知或重复"):
            self.validate({"items": [*self.model_items, self.model_items[0]]})

    def test_invalid_json_and_duplicate_fields_are_rejected(self):
        cases = [
            ("not JSON", "不是合法的 JSON"),
            ('{"items": [], "items": []}', "重复的 JSON 字段"),
        ]
        for response, message in cases:
            with self.subTest(response=response):
                with self.assertRaisesRegex(ValueError, message):
                    validate_grading_response(response, problem=self.problem, evidence=self.evidence)

    def test_response_cannot_supply_a_total_or_omit_a_reason(self):
        with self.assertRaisesRegex(ValueError, "仅包含 items"):
            self.validate({"items": self.model_items, "suggested_score": 30})
        self.model_items[0]["reason"] = " "
        with self.assertRaisesRegex(ValueError, "理由必须是非空字符串"):
            self.validate({"items": self.model_items})

    def test_incorrect_top_level_structure_has_specific_diagnostics(self):
        cases = [
            (self.model_items, "顶层必须是 JSON 对象"),
            ({"results": self.model_items}, "顶层缺少 items"),
            ({"items": self.model_items[0]}, "items 必须是 JSON 数组"),
            ({"items": self.model_items, "summary": "extra"}, "包含额外字段"),
        ]
        for data, message in cases:
            with self.subTest(data=data):
                with self.assertRaisesRegex(ValueError, message):
                    self.validate(data)

    def test_incomplete_or_conflicting_simulation_cannot_build_a_prompt(self):
        with self.assertRaisesRegex(ValueError, "一一对应"):
            build_grading_prompt(
                problem=self.problem, source="module counter; endmodule", evidence=self.evidence[:1]
            )
        self.evidence[1]["passed"] = True
        with self.assertRaisesRegex(ValueError, "仿真通过状态"):
            build_grading_prompt(
                problem=self.problem, source="module counter; endmodule", evidence=self.evidence
            )
