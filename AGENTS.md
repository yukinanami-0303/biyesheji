# 项目协作指南

## 项目目标与现状

《基于大模型辅助的 Verilog 语言编程与评分系统的设计与实现》面向计算机组成原理课程设计，目标是根据仿真证据评测 Verilog 作业，并辅助学生定位错误、教师复核成绩。

- **已实现本地命令行评测**。在 Windows 上传入计数器源码，由 Icarus Verilog 编译和仿真，再由 Python 输出 JSON，包含评测状态、分项得分和失败证据。
- **后续计划**包括通用题目配置、评测记录存储、大模型反馈、学生网页和教师复核。
- **待确认事项**包括正式题目与接口、评分权重、编译失败的计分方式、大模型平台及模型建议是否计入成绩。当前分值用于演示，详细设计见 [软件设计说明](docs/软件设计说明.md)。

## 主要文件与目录

| 路径 | 职责 |
| --- | --- |
| `grade_counter.py` | 命令行入口，组织编译和仿真，解析测试记录、计算功能分并输出 JSON。 |
| `icarus_tools.py` | 调用 `iverilog.exe` 和 `vvp.exe`，设置工作目录、子进程 PATH 和超时，返回输出及退出码。 |
| `exercises/counter/` | `counter_tb.v` 负责激励和采样，目录内还有两种正确实现及同步复位、饱和计数两个反例。 |
| `tests/test_grade_counter.py` | 用真实编译仿真检查样例得分和失败证据，并测试语法错误与模拟超时。 |
| `docs/` | 保存系统设计、开发计划和验证结果。 |

## 运行与验证

已验证环境为 Windows 11、PowerShell、Python 3.14.3、MSYS2 UCRT64 的 Icarus Verilog 13.0。现有 Python 代码使用标准库。工具目录默认为 `D:\MSYS2\ucrt64\bin`，调用模块只调整工具子进程的 PATH。

在项目根目录执行以下命令。

```powershell
python -B -X utf8 .\grade_counter.py .\exercises\counter\correct.v
python -B -X utf8 .\grade_counter.py .\exercises\counter\sync_reset.v
python -B -m unittest discover -s tests -v
```

按当前演示规则，两种正确实现各得 100 分，同步复位反例得 70 分，饱和计数反例得 80 分。判断评测结果时读取 JSON 的 `status` 和 `tests`，因为功能测试失败时 CLI 仍可正常生成报告并以 0 退出。

## 修改与交付规则

- 优先复用现有代码和 Python 标准库，选择简单、稳定、易懂的方案，避免引入任务用不到的依赖和抽象。
- 修改工具调用、评分逻辑、测试台或 JSON 输出等重要模块前，说明设计思路、影响范围及验证方法。完成后解释关键代码和实际行为。
- 开工前查看 Git 状态，保留已有功能和用户尚未提交的修改。未获明确授权时，不执行 `git commit`、`git push` 或修改系统环境配置，包括 Windows 的系统或用户 PATH。
- 修改代码后运行相关测试。涉及评测主流程、工具调用或 Testbench 时，运行上面的回归测试。报告执行的命令、实际结果及未验证项，并标明哪些故障是模拟的。
- 保持编译错误、功能测试失败和服务异常的区分。服务异常保留诊断，分数保持为空。修改测试点时同步核对 Testbench、分值表和回归断言。
