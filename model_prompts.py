"""兼容原有的模型提示词导入路径。"""

from backend.model_feedback.model_prompts import (
    RESPONSE_FORMAT,
    SimulationObservation,
    build_prompt_pair,
)

__all__ = ["RESPONSE_FORMAT", "SimulationObservation", "build_prompt_pair"]
