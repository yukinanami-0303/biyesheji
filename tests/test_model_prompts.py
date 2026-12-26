"""验证模型对照提示词的构造。"""

import json
import unittest

from backend.model_feedback.model_prompts import SimulationObservation, build_prompt_pair


class ModelPromptTests(unittest.TestCase):
    def test_only_evidence_differs_between_prompts(self):
        requirements = "实现二选一选择器，sel 为 1 时输出 b，否则输出 a。"
        source = "module mux(input a, b, sel, output y);\nassign y = a;\nendmodule\n"
        evidence: list[SimulationObservation] = [
            {"case_id": "select_b", "time_ns": 10, "expected": "1", "actual": "0", "passed": False}
        ]

        prompts = build_prompt_pair(requirements=requirements, source=source, evidence=evidence)
        baseline = prompts["without_simulation"]
        augmented = prompts["with_simulation"]
        prefix = baseline + "\n\n仿真测试摘要\n"
        self.assertIn(requirements, baseline)
        self.assertIn("2 | assign y = a;", baseline)
        self.assertNotIn("select_b", baseline)
        self.assertTrue(augmented.startswith(prefix))
        self.assertEqual(json.loads(augmented[len(prefix):]), evidence)

    def test_requirements_can_describe_another_circuit(self):
        requirements = "实现 D 触发器，在 clk 上升沿将 d 保存到 q。"
        source = (
            "module dff(input clk, d, output reg q);\n"
            "always @(posedge clk) q <= d;\nendmodule\n"
        )
        evidence: list[SimulationObservation] = [
            {"case_id": "capture_d", "time_ns": 6, "expected": "1", "actual": "1", "passed": True}
        ]
        prompts = build_prompt_pair(
            requirements=requirements,
            source=source,
            evidence=evidence,
        )
        self.assertIn(requirements, prompts["without_simulation"])
        self.assertIn("2 | always @(posedge clk) q <= d;", prompts["without_simulation"])
        self.assertIn("capture_d", prompts["with_simulation"])

    def test_missing_evidence_cannot_generate_an_experiment(self):
        with self.assertRaisesRegex(ValueError, "仿真证据"):
            build_prompt_pair(requirements="实现组合逻辑。", source="module logic; endmodule", evidence=[])
