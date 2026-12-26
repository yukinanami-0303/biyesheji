"""保留原来的计数器提示词演示命令。"""

from assess_submission import main as assess_main
from backend.simulation.grade_counter import COUNTER_CONFIG_PATH


def main() -> None:
    assess_main(default_problem=COUNTER_CONFIG_PATH, experiment_by_default=True)


if __name__ == "__main__":
    main()
