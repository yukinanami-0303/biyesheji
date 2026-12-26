# 项目协作指南

## 项目目标与现状

《基于大模型辅助的 Verilog 语言编程与评分系统的设计与实现》面向计算机组成原理课程设计，目标是根据仿真证据评测 Verilog 作业，并辅助学生定位错误、教师复核成绩。

- **已实现本地命令行评测**。同一个入口已验证 4 位计数器和 1 位二选一选择器。Icarus Verilog 负责编译仿真，Python 输出评测状态、分项得分和失败证据。
- **已实现本地题目配置**。题面、公开样例、Testbench 路径和演示采分点保存在 JSON，评测和提示词共用该配置。
- **已实现判分请求、响应校验和智谱 API 客户端**。`glm-4-flash-250414` 已通过计数器反例和两份选择器样例的真实联调，建议分分别为 70、100 和 50。选择器反例的真实模型响应定位到第 5 行，按建议修复的临时副本重新仿真得 100 分。
- **已实现本地评测记录存储**。评测时可选用 SQLite 保存题目版本、Testbench、源码和评测报告，并按提交编号查询。
- **后续计划**包括教师在线发布题目、学生网页、按身份查询评测和教师复核。
- **待确认事项**包括正式题目与接口、评分权重、编译失败的计分方式、大模型平台及模型建议是否计入成绩。当前分值用于演示，详细设计见 [软件设计说明](docs/软件设计说明.md)。

## 主要文件与目录

| 路径 | 职责 |
| --- | --- |
| `backend/problems/` | 读取和校验本地题目配置。 |
| `backend/simulation/` | `icarus_tools.py` 调用 Icarus 工具并控制环境与超时。`grader.py` 按题目配置运行仿真并计算演示功能分。`grade_counter.py` 保留计数器专用入口。 |
| `backend/model_feedback/` | `model_prompts.py` 生成对照提示词。`model_grading.py` 生成分项判分提示词，并校验分数、证据引用和可选源码位置。`zhipu_client.py` 调用智谱标准 API。 |
| `backend/storage/` | `sqlite_store.py` 使用 SQLite 保存题目快照、提交源码和评测报告，并按编号查询。 |
| 根目录 `grade_counter.py`、`icarus_tools.py`、`model_prompts.py` | 保留已有命令或导入路径，实现位于 `backend/`。 |
| `assess_submission.py` | 按 `--problem` 选择题目，支持本地评测、提示词生成、响应校验、单次模型调用和可选的评测存储。 |
| `assessment_history.py` | 按提交编号从指定的 SQLite 数据库只读查询评测记录。 |
| `counter_prompt_demo.py` | 保留原有计数器演示命令，默认生成对照提示词。 |
| `exercises/counter/` | `problem.json` 保存题目与演示评分规则，`counter_tb.v` 负责激励和采样，目录内还有两种正确实现和两个反例。 |
| `exercises/mux2/` | 二选一选择器的题目配置、Testbench、正确实现和忽略选择信号的反例。 |
| `tests/test_grade_counter.py` | 用真实编译仿真检查样例得分和失败证据，并测试语法错误与模拟超时。 |
| `tests/test_grade_submission.py` | 验证两道题共用评测入口、位宽校验和编译错误分类。 |
| `tests/test_model_prompts.py` | 使用不同电路检查提示词的通用性、两组输入的变量控制及缺少证据时的处理。 |
| `tests/test_model_grading.py` | 用模拟返回验证判分提示词、分值范围、证据引用、源码位置和建议分汇总。 |
| `tests/test_zhipu_client.py` | 使用模拟 HTTP 响应验证请求、用量、异常处理及保留本地评测结果的行为。 |
| `tests/test_problem_config.py` | 检查配置读取、分值、测试点编号和 Testbench 路径。 |
| `tests/test_sqlite_store.py` | 验证题目版本、提交记录及真实仿真报告的写入和命令行查询。 |
| `docs/` | 保存系统设计、开发计划和验证结果。 |

## 运行与验证

已验证环境为 Windows 11、PowerShell、Python 3.14.3、MSYS2 UCRT64 的 Icarus Verilog 13.0。现有 Python 代码使用标准库。工具目录默认为 `D:\MSYS2\ucrt64\bin`，调用模块只调整工具子进程的 PATH。

在项目根目录执行以下命令。

```powershell
python -B -X utf8 .\grade_counter.py .\exercises\counter\correct.v
python -B -X utf8 .\grade_counter.py .\exercises\counter\sync_reset.v
python -B -X utf8 .\counter_prompt_demo.py .\exercises\counter\sync_reset.v
python -B -X utf8 .\counter_prompt_demo.py .\exercises\counter\sync_reset.v --grading-prompt
python -B -X utf8 .\assess_submission.py --problem .\exercises\mux2\problem.json .\exercises\mux2\ignore_select.v
python -B -m unittest discover -s tests -v
```

按当前演示规则，同步复位反例得 70 分，饱和计数反例得 80 分，忽略选择信号的选择器反例得 50 分。判断评测结果时读取 JSON 的 `status` 和 `tests`，因为功能测试失败时 CLI 仍可正常生成报告并以 0 退出。

本地评测或在线判分可通过 `--database .\local_data\assessments.sqlite3` 存档。使用 `assessment_history.py` 传入同一库路径和报告中的 `submission_id` 查询。`local_data/` 由 Git 忽略。修改已经存档的题目配置或 Testbench 时，应增加题目 `version`。

在线调用需显式使用 `--call-model` 并在当前终端设置 `ZHIPU_API_KEY`。默认模型为 `glm-4.7-flash`，持续繁忙时可用 `--model glm-4-flash-250414` 发起一次独立请求。密钥只从环境变量读取，首次联调方法见 [软件设计说明](docs/软件设计说明.md)。默认评测、离线提示词和回归测试均无需调用外部模型。

## 开发与讲解流程

1. **开发前说明功能和调用关系。** 简要说清要解决的问题、功能属于哪个模块、输入从哪里来、输出交给谁，以及如何复用已有代码。修改工具调用、评分逻辑、Testbench 或 JSON 输出等重要模块前，同时说明设计思路、影响范围和验证方法。
2. **完成后逐个介绍新增文件。** 给出文件路径和用途，说明核心函数、类或配置字段怎样工作，以及在哪一步被调用。变动影响已有文件时，解释重要改动及原因。优先用一个实际样例串起调用和数据流，方便在 IDE 中跟读。
3. **用测试验证并报告结果。** 修改代码后运行相关测试。涉及评测主流程、工具调用或 Testbench 时，运行上面的回归测试。写清执行的命令、实际结果和未验证事项，区分真实运行和模拟故障。说明当前能做到什么、下一步要接入什么。
4. **有疑问时先讲清再继续。** 用户询问某段代码或某个模块时，先结合实际代码解释职责、输入、输出和调用顺序，再继续已明确的开发工作。

## 修改与交付规则

- 优先复用现有代码和 Python 标准库，选择简单、稳定、易懂的方案，避免引入任务用不到的依赖和抽象。
- 开工前查看 Git 状态，保留已有功能和用户尚未提交的修改。未获明确授权时，不执行 `git commit`、`git push` 或修改系统环境配置，包括 Windows 的系统或用户 PATH。
- 保持编译错误、功能测试失败和服务异常的区分。服务异常保留诊断，分数保持为空。修改测试点时同步核对 Testbench、分值表和回归断言。

## 模块完成后的版本管理

1. 一个模块完成并验证后，说明改动范围、测试结果、拟用的提交信息和目标分支，征求用户是否提交并推送。提交信息可用中文，简要说明本次改动。把密钥、评测数据库和本次范围以外的修改排除在拟提交内容之外。
2. 仅在用户明确同意后，按确认的范围执行 Git 提交和推送。每次提交都填写提交信息。提交后报告提交号和实际提交信息，推送成功后注明远程分支。
3. 提交或推送失败时，分析具体报错，说明本地提交是否已创建，并给出用户可在自己终端运行的命令。需要交互认证时由用户在终端完成。用户选择暂不推送时，保留工作区改动。
