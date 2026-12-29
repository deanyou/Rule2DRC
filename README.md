
<h1 align="center">Rule2DRC</h1>

<p align="center">
  <img src="assets/overview.png" width="500" alt="Rule2DRC overview">
</p>


<p align="center">
  <b>A LLM benchmark for generating Design Rule Checking (DRC) scripts from natural-language design-rule specifications.</b>
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2605.15669"><img src="https://img.shields.io/badge/arXiv-2605.15669-b31b1b.svg"></a>
  <a href="https://jinukkim.me/blog/rule2drc/"><img src="https://img.shields.io/badge/Project-Rule2DRC-blue"></a>
  <a href="https://jinukkim.me/blog/rule2drc/leaderboard/"><img src="https://img.shields.io/badge/Leaderboard-Rule2DRC-8A2BE2"></a>
  <a href="https://huggingface.co/papers/2605.15669"><img src="https://img.shields.io/badge/HF%20Papers-2605.15669-yellow"></a>
  <a href="https://huggingface.co/datasets/jusjinuk/Rule2DRC"><img src="https://img.shields.io/badge/Dataset-Hugging%20Face-green"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-orange"></a>
</p>

## Overview

Manufacturable chips should satisfy thousands of geometry-based design rules. **Design Rule Checking (DRC)** enforces these rules by running executable scripts written in domain-specific languages on layouts and checking constraints such as widths, spacings, enclosures, and overlaps. Writing DRC scripts from natural-language specifications is labor-intensive and requires specialized EDA expertise.

**Rule2DRC** evaluates whether an LLM agent can synthesize runnable KLayout DRC Ruby scripts from these specifications. Each problem contains a natural-language rule, layer definitions, the gold DRC script, and labeled GDS testcases. A generation is evaluated as successful only if the generated script compiles and matches all testcase labels for the problem. The benchmark contains **1,000 problems** and **13,921 labeled GDS testcases**.

## 项目意义

芯片制造前必须通过数千条几何设计规则。**DRC (Design Rule Check)** 通过在版图上运行领域特定语言（如 KLayout Ruby）编写的脚本来执行这些规则检查。从自然语言规范编写 DRC 脚本耗时且需要深厚的 EDA 专业知识。

Rule2DRC 填补了三个空白：

1. **标准化评估** — 此前 LLM-for-EDA 缺乏客观的、基于执行的基准测试。Rule2DRC 提供 1000 个问题，每个包含标准答案脚本和标注好的 GDS 测试用例，使 DRC 生成能力可量化。

2. **执行验证** — 生成的脚本必须在 KLayout 中编译通过且对所有测试用例分类正确（每个 category F1=1.0）才算成功，超越语法检查，验证语义正确性。

3. **测试生成驱动的候选选择** — SplitTester 方法利用 LLM 生成的 GDS 测试用例区分候选脚本，在没有标准测试用例的情况下实现 Best-of-N 选择。

**对 EDA 工作流的影响：**

| 方面 | Rule2DRC 之前 | 使用 Rule2DRC 之后 |
|------|-------------|-------------------|
| 脚本编写 | 专家手工编写，耗时数小时 | LLM 生成，分钟级完成 |
| 评估方式 | 人工审查 | 自动化 F1 评分 |
| 基准测试 | 非标准化、不可复现 | 标准化 1000 问题套件 |

**局限性：** 本 benchmark 仅覆盖 SKY130 的单规则问题；真实 PDK 有多规则、层次化约束。这是迈向完整 DRC 自动化的第一步。

## 模拟版图 Matching/Symmetry 扩展

在原始 Rule2DRC 基础上，新增 **5 个模拟版图规则**问题，覆盖 matching 和 symmetry 检查：

| 问题 ID | 规则类型 | 检查内容 | Category |
|---------|---------|---------|----------|
| 1001_diff_pair_sym | 差分对对称性 | 左右器件尺寸一致、关于 Y 轴镜像对称 | DIFF_PAIR_ASYMMETRIC |
| 1002_curr_mirror | 电流镜匹配 | 镜像管 active area (W×L) 相等 | CURR_MIRROR_MISMATCH |
| 1003_ccentroid_res | 共质心电阻阵列 | A-B-B-A 交叉排列，偶数个元素 | CCENTROID_VIOLATION |
| 1004_axis_sym | 轴对称性 | 所有结构关于 Y 轴镜像对称 | AXIS_ASYMMETRIC |
| 1005_orient_match | 电阻方向匹配 | 匹配电阻方向一致（全水平或全垂直） | ORIENT_MISMATCH |

### 检查方法

由于 KLayout DRC DSL 不支持直接的对称/matching 检查，采用 **Ruby 脚本 + RDB 输出** 方案：

```bash
# 运行模拟版图检查
klayout -b -r problems/1001_diff_pair_sym/gold/1001_diff_pair_sym.drc \
  -rd input=<test.gds> -rd output=<result.rdb>
```

检查逻辑：
- **对称性**: 比较 Y 轴左右两侧的多边形数量、面积、尺寸
- **匹配**: 比较配对器件的面积和尺寸
- **共质心**: 检查元素数量（偶数）、首尾对称性、A-A-B-B 分组检测
- **方向**: 比较多边形宽高比判断水平/垂直方向

### 评估结果

```
1001_diff_pair_sym: pass=OK fail=OK  F1=1.0
1002_curr_mirror:   pass=OK fail=OK  F1=1.0
1003_ccentroid_res: pass=OK fail=OK  F1=1.0
1004_axis_sym:      pass=OK fail=OK  F1=1.0
1005_orient_match:  pass=OK fail=OK  F1=1.0
```

### 文件结构

```
problems/1001_diff_pair_sym/
├── spec.yaml                      # 问题定义（NL 规则 + 层定义）
├── gold/
│   ├── 1001_diff_pair_sym.drc     # Gold DRC（Ruby 脚本）
│   └── check_sym.rb               # 对称检查核心逻辑
└── data/gds/
    ├── labels.csv                 # 标注
    ├── pass/*.gds                 # 应通过的版图
    └── fail/*.gds                 # 应失败的版图
```

## spec2drc: Foundry 规范 → DRC 脚本生成器

将结构化 DRC 规范（YAML）自动转换为可执行的 KLayout DRC Ruby 脚本。

### 使用方法

```bash
# 从 YAML spec 生成 DRC 脚本
python scripts/spec2drc.py examples/sky130_m1_rules.yaml -o output.drc

# 查看支持的规则类型
python scripts/spec2drc.py --list-rules

# 直接输出到终端
python scripts/spec2drc.py examples/nsm_keepout_spec.yaml
```

### Spec 格式

```yaml
id: my_drc_rules
title: "My DRC Rules"

layers:
  met1: [68, 20]      # layer号, datatype
  via: [68, 44]

categories:
  - M1_MIN_WIDTH
  - M1_MIN_SPACE

rules:
  - type: width_min        # 规则类型
    layer: met1            # 应用层
    threshold: 0.14        # 阈值 (um)
    category: M1_MIN_WIDTH # 输出类别
    text: "Metal1 minimum width is 0.14 um"
```

### 支持的规则类型

| 类型 | 说明 | 示例 |
|------|------|------|
| `width_min` | 最小宽度 | `layer.width(0.14.um)` |
| `width_max` | 最大宽度 (sized) | `layer.sized(-d/2).sized(d/2)` |
| `spacing` | 层间间距 | `layer1.separation(layer2, X.um)` |
| `spacing_self` | 同层自间距 | `layer.space(X.um)` |
| `enclosed` | 包围检查 | `inner.enclosed(outer, X.um)` |
| `inside` | 必须在内部 | `layer - outer` |
| `overlap` | 重叠检查 | `layer1 & layer2` |
| `no_overlap` | 不应重叠 | `layer1 & layer2` |
| `separation` | 分离间距 | `layer1.separation(layer2, X.um)` |
| `extension` | 扩展检查 | `layer - other.sized(X.um)` |
| `expression` | 自定义表达式 | 任意 DRC 表达式 |

### 示例

```bash
# 生成综合模拟版图 DRC 脚本
python scripts/spec2drc.py examples/analog_comprehensive_spec.yaml -o analog.drc

# 验证生成的脚本
klayout -b -r analog.drc -rd input=test.gds -rd output=result.rdb
```

### 工作流

```
Foundry PDF/文档
    ↓ (人工/LLM 提取)
YAML Spec 文件
    ↓ (spec2drc.py)
KLayout DRC 脚本
    ↓ (klayout -b -r)
RDB 违规报告
    ↓ (eval.py)
评估结果 (F1 Score)
```

### 生成前接口门禁（gate）

`spec2drc.py` 在生成 DRC 之前先跑一道接口层门禁。门禁用 Z3 检查规则之间能不能拼在一起。

检查四项：

| 检查 | 内容 |
|------|------|
| `A_unit_dimensions` | 每个字段的单位必须是 `um` |
| `B_rule_domain` | 每条规则的条件齐不齐，单独是否可满足 |
| `C_joint_composition` | 全部规则加场景预算一起可满足；不可满足时给出冲突类别 |
| `D_derived_bounds` | 推导界：最小 pitch = width_min + spacing_min；最小外层宽度 = 内层最小宽度 + 2×围栏量。内层没有 width_min 时给符号形式 |

场景约定：spec `examples/foo.yaml` 旁边如果有 `examples/foo.scenario.yaml` 就自动使用。`--scenario PATH` 可覆盖。场景里是 pitch 预算和外层宽度预算。预算只是假设，不是 foundry 规则。

阻塞规则：

- A 或 B 失败：一定阻塞。
- C 失败：阻塞。
- D 的预算项失败：有场景时阻塞。没有场景时 D 只作信息输出。

命令行：

```bash
# 默认：先过门禁，再生成
python scripts/spec2drc.py examples/sky130_m1_rules.yaml -o output.drc

# 只跑门禁，不生成
python scripts/spec2drc.py examples/sky130_m1_rules.yaml --gate-only

# 跳过门禁
python scripts/spec2drc.py examples/sky130_m1_rules.yaml --no-gate
```

退出码：

| 退出码 | 含义 |
|--------|------|
| 2 | 门禁阻塞。不写任何输出；如果 `-o` 目标已存在，会删掉它 |
| 3 | z3 装不上（且没有 `--no-gate`）。拒绝继续，不会静默生成 |
| 4 | 场景文件读不到，或 `--no-gate` 与 `--gate-only` 同时给 |

门禁摘要打到 stderr。stdout 仍然只有生成的 DRC。

z3 属于可选依赖：

```bash
pip install 'rule2drc[gate]'
```

边界：

- 只查接口层面的一致性。不是 DRC 运行，不查版图。
- 没有验证规则跟真实工艺手册一致。
- 预算是假设。UNSAT 只说明这套假设下拼不起来。
- 默认仅接受 width_min、spacing_self、enclosed、separation、no_overlap。旧模板仅可对可信输入显式使用 `--no-gate`，仍验证字段。

## News

- **Aug 2026**: We will present Rule2DRC at [Agentic AI Summit 2026 @ UC Berkeley](https://rdi.berkeley.edu/events/agentic-ai-summit-2026).
- **May 2026**: Rule2DRC is released and accepted to ICML 2026.

## Dataset

The dataset is hosted on Hugging Face:

```python
from datasets import load_dataset

tasks = load_dataset("jusjinuk/Rule2DRC", "tasks", split="test")
testcases = load_dataset("jusjinuk/Rule2DRC", "testcases", split="test")
```

The `tasks` config has one row per benchmark problem, including `problem_id`, `prompt`, `spec_yaml`, `gold_drc`, and metadata. The `testcases` config has one row per GDS testcase, including `problem_id`, `gds_path`, `label`, `labels_json`, and binary `gds` bytes.

First materialize the Hugging Face dataset into the directory layout expected by the evaluation scripts:

```bash
python scripts/materialize_hf_dataset.py
```

This creates:

```text
problems/{problem_id}/spec.yaml
problems/{problem_id}/gold/{problem_id}.drc
problems/{problem_id}/data/gds/labels.csv
problems/{problem_id}/data/gds/{pass,fail}/*.gds
```

## Installation

Install Python dependencies:

```bash
uv sync
source .venv/bin/activate
```

KLayout is required for DRC execution. See [KLAYOUT.md](./KLAYOUT.md) for installation instructions, then make sure `klayout` is on `PATH`:

```bash
klayout -v
```

## Quick Start

Render a prompt:

```bash
python evaluate/make_prompt.py problems 0001
```

Evaluate the gold decks:

```bash
python eval.py --dir problems --jobs 100
```

Evaluate a single problem:

```bash
python eval.py --dir problems --problem 0001 --jobs 1
```

Outputs are written under `out_eval/`.

## Generating and Evaluating Model Outputs

The generation scripts use an OpenAI-compatible API. By default, the wrappers point to local vLLM at `http://127.0.0.1:8000/v1`.

### Start vLLM

Start an OpenAI-compatible server, for example:

```bash
export OPENAI_API_KEY=dummy
bash scripts/vllm/run_vllm.sh openai/gpt-oss-120b 8000
```

Most wrappers can be configured with environment variables such as `MODEL`, `BASE_URL`, `API_KEY`, `PROBLEMS_DIR`, `JOBS`, and `REASONING_EFFORT`.

### Generate Best-of-N (BoN) Candidates and Initial GDS Tests

Generate the maximum BoN candidate pool once:

```bash
bash scripts/run_bon.sh 60
```

This writes a Bon60 run under `out_drc/problems/{bon60_run}/`. Reuse this same directory for Bon10 x 3, Bon15 x 3, and Bon20 x 3 by partitioning the candidates into pools.

Generate self-generated GDS tests for candidate selection:

```bash
bash scripts/run_gen_tests.sh 8
```

This writes a test-generation run under `out_gds/problems/{gds_run}/`.

### Score Generated Tests

Bon60 is only the shared candidate source. Reported settings partition it into smaller pools:

| Setting | `<cand_min>` | `<cand_max>` | `<pool_size>` |
|:---|---:|---:|---:|
| Bon10 x 3 runs | 0 | 30 | 10 |
| Bon15 x 3 runs | 0 | 45 | 15 |
| Bon20 x 3 runs | 0 | 60 | 20 |

First score the generated GDS tests on the chosen partition. Scoring wrappers take `<cand_min> <cand_max> <pool_size>`:

```bash
# Generated Tests baseline
bash scripts/score_generated_tests.sh out_drc/problems/{bon60_run} out_gds/problems/{gds_run} <cand_min> <cand_max> <pool_size>
```

### Run Tester Agents

Run tester agents after `score_generated_tests.sh`, since they reuse generated-test scores and artifacts. `score_ours.sh` runs **SplitTester (Ours)**; the other scripts run comparison baselines.

```bash
# SplitTester (Ours)
bash scripts/score_ours.sh out_drc/problems/{bon60_run} out_gds/problems/{gds_run} <cand_min> <cand_max> <pool_size>

# S* baseline
bash scripts/score_s_star.sh out_drc/problems/{bon60_run} out_gds/problems/{gds_run} <cand_min> <cand_max> <pool_size>

# CodeMonkey-style baseline
bash scripts/score_codemonkey_select.sh out_drc/problems/{bon60_run} out_gds/problems/{gds_run} <cand_min> <cand_max> <pool_size>

# LLM judge baseline
bash scripts/score_llm_judge.sh out_drc/problems/{bon60_run} <cand_min> <cand_max> <pool_size>
```

### Aggregate Scores

Aggregate with the corresponding method key. Aggregation also takes `<cand_min> <cand_max> <pool_size>`:

```bash
bash scripts/aggregate_bon_scores.sh out_drc/problems/{bon60_run} <method_key> <cand_min> <cand_max> <pool_size> out_gds/problems/{gds_run}
```

Method keys:

- `generated_tests`: select by self-generated GDS tests.
- `generated_tests_ours`: select with **SplitTester (Ours)**.
- `generated_tests_s_star`: select with the S* baseline.
- `generated_tests_codemonkey_select`: select with the CodeMonkey-style baseline.
- `llm_judge`: select with an LLM judge over generated DRC code.

Aggregated JSON files are saved under the BoN run directory as `bon_pool<pool_size>__<method_key>.json`, for example `out_drc/problems/{bon60_run}/bon_pool10__generated_tests_ours.json`.

## Leaderboard

The public leaderboard lives at [jinukkim.me/blog/rule2drc/leaderboard](https://jinukkim.me/blog/rule2drc/leaderboard/). It reports single-sample (Sample-1) success and error rates on the public set, with and without the KLayout API documentation in context.

To evaluate a model through any OpenAI-compatible API (e.g., [OpenRouter](https://openrouter.ai)):

```bash
export OPENROUTER_API_KEY=sk-or-...
bash scripts/leaderboard/run_eval.sh openai/gpt-oss-120b medium
```

This generates one DRC script per problem in both context settings, evaluates them with KLayout, and prints the success/error rates along with a ready-to-paste leaderboard row. To submit a result, open an issue or pull request with the printed row.

## Citation

```bibtex
@InProceedings{kim2026rule2drc,
  title     = {{Rule2DRC: Benchmarking LLM Agents for DRC Script Synthesis with Execution-Guided Test Generation}},
  author    = {Kim, Jinuk and Byun, Junsoo and Hwang, Donghwi and Park, Seong-Jin and Song, Hyun Oh},
  booktitle = {Proceedings of the 43rd International Conference on Machine Learning},
  year      = {2026},
  volume    = {306},
  series    = {Proceedings of Machine Learning Research},
  publisher = {PMLR}
}
```

## License

MIT

### 整数网格和规则报告

在 spec 顶层指定 `dbu_nm`（默认 1）与 `grid_nm`（默认一个 DBU，必须为 DBU 整数倍）。
阈值与预算单位为 μm。最小值逐条向上取整到制造网格，预算不向上放宽。
生成脚本使用取整后的阈值。输入版图自身是否对齐网格需要额外检查。

```sh
python scripts/spec2drc.py examples/analog_comprehensive_spec.yaml --report-json
python tests/test_spec_gate.py
python -m unittest discover -s tests -p 'test_grid.py'
```

JSON 的 coverage 按源规则序号统计可建模性，同名 category 不合并。
ir 使用整数 DBU。gate.derived 使用 μm，含最小 pitch 和外层宽度。
报告要求全部检查通过才返回 0。覆盖率不代表版图通过率。

### 单规则矩形修复样本

```sh
python scripts/repair_samples.py examples/analog_comprehensive_spec.yaml --per-rule 10 > samples.jsonl
python -m unittest discover -s tests
```

先检查整个 spec 和同名场景预算，再按单条规则构造边界合法矩形并扰动。
每行包含原始规则序号、DBU、合法样本、违规样本、修复动作、代价和修复结果。
只在进程退出码为 0 时消费完整文件。测试可选安装 klayout-pya extra 复核几何。

Python 接口 `gate.repair.solve(rule, boxes, grid, locked=False, limit=None)`
接收 IR 中的一条规则、整数 DBU 坐标 [左, 下, 右, 上] 列表与 grid_dbu。
返回 clean、repaired、unsat 或 unknown。locked 锁定可编辑的矩形，limit 限制总编辑代价。
Z3 在以下动作内最小化 L1 代价，等价解按参数顺序择优。

- width_min 向外扩展唯一矩形。enclosed 固定第一个内层矩形，扩展第二个外层矩形。
  参数依次是左、下、右、上四条边的非负外扩量。
- spacing_self、separation 和 no_overlap 固定第一个矩形，平移第二个，参数为 dx、dy。
  间距采用 L∞，相切允许用于 no_overlap。同层间距样本只生成正间隙。
  最小宽度或间距仅一个网格时无法构造正的次阈值样本，会报错。

这是独立矩形的局部标签。斜向距离、合并多边形、相邻规则、网络连通性与签核不在保证范围内。

### P1.5 联合修复与 Rust 交叉检查

从 [virtuoso-floorplan](https://github.com/deanyou/virtuoso-floorplan/tree/5e7fbdd03b881fc1de7470493efc7c89a6df1205) 获取上述固定版本的工作树，作为下面的 ../virtuoso-floorplan。使用 Cargo、Rust 2021 和 Python gate 依赖。

```sh
sh native/build.sh ../virtuoso-floorplan /tmp/rect-check
python scripts/repair_joint.py examples/sky130_m1_rules.yaml examples/joint_scene.json --native /tmp/rect-check
python tests/test_spec_gate.py
RECT_CHECK=/tmp/rect-check python -m unittest discover -s tests -v
```

场景中 layers、boxes、modes 以相同下标标识矩形，坐标是整数 DBU。
lock 固定，move 平移，expand 只向外扩边，both 允许二者组合。limit 可限制所有平移绝对量和外扩量之和。
hosts 每一项为 [规则序号, 内层矩形下标, 外层矩形下标]，均从 0 开始。包围关系必须显式提供。
其余规则自动覆盖场景中全部适用矩形及矩形对。按规则序号和对象下标比较前后违规集合，任何残留或新增违规都不接受。
求解限时 5 秒。unsat 仅指给定动作和预算下无解。unknown 不算无解。CLI 仅在 clean 或 repaired 且原生复核成功时返回 0。
桥接程序批量调用 floorplan-core 的 Rect，间距用扩张矩形的正面积相交实现 L∞，接触边界允许。坐标和阈值绝对值最多 2^48 DBU。
原生程序缺失、超时、输出不完整或不一致都会阻止 CLI 输出提案。Python solve_joint 单独使用只做 Python 几何复核。

**适用范围**　局部独立矩形，所有同层矩形按独立对象检查。没有同网合并、连通性、版图窗口外的邻居或工艺签核语义。
示例只输出提案，不修改版图。基准复现方法与限制见 [P1.5 报告](benchmarks/joint.md)。

### P1.6 GDS 窗口、连通性与差分复核

安装 gate 和 klayout-pya 两个 extra，按上节构建原生桥。用 [SKY130 HD 固定版本](https://github.com/google/skywater-pdk-libs-sky130_fd_sc_hd/tree/ac7fb61f06e6470b94e8afdf7c25268f62fbd7b1/cells) 的 cells 目录复现。

```sh
export SKY130_CELLS=../skywater-pdk-libs-sky130_fd_sc_hd/cells
export RECT_CHECK=/tmp/rect-check
python scripts/gds_window.py examples/sky130_window.yaml \
  "$SKY130_CELLS/dfxtp/sky130_fd_sc_hd__dfxtp_1.gds" \
  --window 0 0 1300 2720 --native "$RECT_CHECK"
python tests/test_spec_gate.py
python -m unittest discover -s tests -v
```

- 输入窗口为左、下、右、上四个整数 DBU，多顶层时加 `--top`。递归展开实例及阵列，保留完整曼哈顿多边形。
  窗口只选择对象，不切断形状。跨界对象锁定，整棵所选顶层层级参与连通和规则复核。
- spec 的 layers 定义绘图层，labels 指定网名文字层，vias 将每种切孔绑定到两层导体。
  根据同层接触和切孔正面积搭接提取物理分量，按层与分量合并金属。网名只作锚点，匿名分量不会按空名字合并。
  点接触、悬空切孔、网名冲突或丢失锚点均拒绝。对共同落点、同尺寸、等间距的完整切孔网格自动识别为刚性阵列。
- 可加 `--candidates moves.json`，此时必须同时给出 `--native`。
  示例 `[[{"ids":[3,4],"delta":[5,0]}],[{"ids":[3,4],"delta":[0,5]}]]` 表示两种备选平移。
  ID 取自同一文件、同一顶层及层顺序的 objects 输出。每个候选可含多个同时执行的平移。
  只返回保持分量划分、逐切孔落点和引脚归属且全部建模规则通过的最低 L1 代价候选。
  纯检查返回 inspection，规则命中见 before，退出 0 表示完成检查。校验分歧或全部候选被拒返回 2。不会写回 GDS。
- KLayout Region 与正交分解、扫描及面积覆盖算法按规则比对通过与否。使用 Square 距离。
  Rust Worker 复核跨多边形间距及禁交的矩形对。两条规则路径共享 KLayout 的 GDS 解码、合并与分解。
  示例为验证正负分支而设置 LI/M1 禁交与分离，实际工艺允许跨层相交，不能拿示例作工艺判定。
- 当前仅适合小单元或已提取的子设计。全局复核会拒绝窗口外已有的违规，导体配对有二次复杂度。
  未建模层、器件端子、原理图等价性、非正交边、非规则阵列自动分组和签核不在保证范围内。

[实测数据与运行命令](benchmarks/window.md)

### P1.7 自动提案与独立回读

按 P1.6 步骤编译新版桥接程序并设置 RECT_CHECK 和 SKY130_CELLS。旧版桥接程序不支持 sweep。
用以下命令检查整个样本集，输出目录必须不存在。

```sh
python scripts/cell_audit.py "$SKY130_CELLS" /tmp/hd-audit --native "$RECT_CHECK"
python scripts/gds_window.py examples/sky130_repair.yaml \
  "$SKY130_CELLS/inv/sky130_fd_sc_hd__inv_1.gds" --window 1 2550 1379 3000 \
  --native "$RECT_CHECK" --auto --steps 4 --cap 256 --export /tmp/checked.gds
```

自动模式沿网格尝试单对象、刚性阵列和平移方向相反的两组对象。另有间距边缘配对和切孔落点投影。在候选数预算内选通过检查且总位移最小的候选。
blocked 只表示本轮没找到能接受的提案。clean 表示原样通过。自动模式仍需人工审阅。
按变动层重算相关规则，并与完整结果逐条核对。Rust 扫描线复核分量之间的间距、分离与禁交。
密集情况下活动集合仍可退化到二次复杂度。

导出保留原始单元及实例层级，在临时文件重新解码并比较已建模层的连通分量几何、网名与规则结果，通过后才创建新文件。
不保证原始层级、属性或未建模电气关系等价。不得覆盖原 GDS。三条示例修复规则不含探针配置中的跨层负例。

矩形有界平移先按总 L1 预算排除不可能的方向，再传播必要位移区间。
仅当候选达到区间代价下界并通过所有谓词时直接接受，否则交给进程内复用的 Z3 Solver。
扩边及无预算路径沿用 Optimize。脚本 joint_z3_bench.py 的 counts 分开统计 interval 与 incremental_z3。

### P1.8 局部边缘修复、切孔重定位与层级导出

沿用 P1.7 的构建、环境变量和 cell_audit 命令。使用新的输出目录。

```sh
python scripts/cell_audit.py "$SKY130_CELLS" /tmp/hd18 --native "$RECT_CHECK"
python scripts/perturb.py /tmp/hd18 /tmp/perturb18 --native "$RECT_CHECK"
```

spacing_self 优先按间距缺口拆分相向平行边的移动量。edge 使用源多边形外轮廓从零开始的边号。
只支持无洞正交多边形的整段法向移动，拒绝自交、切孔变形和越界。
enclosed 可将单孔或刚性阵列投影至矩形落点的允许区间。两种直接提案受 cap 限制，steps 仅限制备用的网格枚举。

导出把顶层编辑逆变换到原单元。回读比对单元、实例变换、阵列参数和已建模几何分量。
共享 master 不自动拆分，选中顶层内其他实例的意外几何变化会导致回读失败。
使用独立的单顶层输入。未验证其他顶层、属性、原理图或代工厂签核。
[数据集、适用范围及性能结果](benchmarks/edges.md)

### P1.9 真实几何扰动与证据

按 P1.6 的固定版本准备 SKY130_CELLS、RECT_CHECK 和 Python 环境，再运行以下命令。

```sh
export INV_SPICE="$SKY130_CELLS/inv/sky130_fd_sc_hd__inv_1.spice"
python scripts/mixed.py "$SKY130_CELLS" "$RECT_CHECK" /tmp/mixed.jsonl
python scripts/mixed_report.py datasets/mixed.jsonl.gz
python tests/test_spec_gate.py
python -Werror -m unittest discover -s tests
```

[实测报告](benchmarks/mixed.md) · [压缩 JSONL 数据集](datasets/mixed.jsonl.gz)

当导出涉及共享子单元，按被编辑的标量实例路径复制共享 master，未选实例继续引用原定义。
阵列元素拆分、同位置同变换且无法唯一区分的实例仍拒绝。规则切孔阵列整体移动与 GDS 实例阵列拆分是不同操作。
导出后重新检查层级及已建模几何。使用单顶层输入。

gate.certificate.emit(candidate, reference, source) 接收包含 after 的候选、compile_ir 输出及包含 before、layers、可选 hosts/locked 的源记录。
它生成带三份输入摘要的 Lean 4 Int 比较定理。verify 调用本地 lean 并检查公理输出。
formalgen_bridge 额外要求调用者提供与相同输入匹配的 FormalGen 验收记录及可导入的 formalgen 包。
缺依赖或验收不通过时不能签发通过结果。证明范围只包括 Python 算出的具体间隙和锁定坐标比较，不涵盖提取算法、数学建模、最优性或 LVS。

### P2.0 几何证明、晶体管对照与动作预测

安装 gate、klayout-pya、policy 三个 extra，按 P1.6 准备 GDS 和同目录下的 SPICE，使用 Lean 4.19.0。

```sh
lean proofs/Geometry.lean
python scripts/prove.py /tmp/Joint.lean
lean /tmp/Joint.lean
export INV_SPICE="$SKY130_CELLS/inv/sky130_fd_sc_hd__inv_1.spice"
python tests/test_spec_gate.py
python -Werror -m unittest discover -s tests
python scripts/signals.py "$SKY130_CELLS" "$RECT_CHECK" > /tmp/signals.jsonl
python scripts/policy.py /tmp/policy.jsonl
MIXED_WORKERS=1 python scripts/mixed.py "$SKY130_CELLS" "$RECT_CHECK" /tmp/gds.jsonl
gzip -c /tmp/gds.jsonl > /tmp/gds.jsonl.gz
python scripts/mixed_report.py /tmp/gds.jsonl.gz
```

[验证报告](benchmarks/p20.md) · [内部信号线记录](datasets/signals.jsonl) · [模型逐例对照](datasets/policy.jsonl.gz)

### P2.1 模拟版图局部联合修复

```sh
python scripts/analog_preview.py examples/analog_joint.yaml
lean proofs/Analog.lean
# 在具备 VCLI、Virtuoso 和 Calibre 的环境中使用与当前编辑窗口匹配的平面快照
python scripts/analog_preview.py scene.yaml --snapshot snapshot.gds --live --deck rules.svrf
```

按[示例](examples/analog_joint.yaml)显式标注矩形、网名、层映射和允许的整数 DBU 平移。
未列 moves 的对象锁定。每个对象都可保持不动，组合上限 100000，超限报错。
联合满足规则及同层异网间距，依次最小化总曼哈顿位移、移动对象数、最大单对象位移。
unsat 仅针对声明的候选域，退出码 2。结果含初始违规、修复坐标和代价。

- tap 检查指定点到同层同网接触矩形的切比雪夫距离。ring 按左、上、右、下检查围合、宽度和四角重叠。
- pair 检查等尺寸、同层、纵坐标、垂直镜像轴和间隙。可用 branches 指定两列有序段 ID，对比层、长边、短边序列。centroid 用 split 划分两个等尺寸单元组，精确比较两轴平均中心并排除面积重叠。
- route 检查同网同层连续段正面积搭接。stack 依次列出金属、切孔、金属等，检查层对、网络、双侧包围和切孔共中心。多个规则共享对象 ID 构成跨层路径。

--snapshot 在临时副本中预览修复并回读，声明层必须完整列出矩形。--live 仅通过 VCLI 读当前窗口的具名网络矩形，逐个核对选定几何及网络。
--deck 仅接受可信、可被 INCLUDE 的规则文件，要求 Calibre 正常退出、生成结果库且汇总为零。
预览成功或异常退出均清理副本，不向 OA 写入。未指定 deck 时不运行 Calibre。
详见[实测与适用边界](benchmarks/p21.md)。

### P2.2 物理网络识别与增量求解

```sh
python -m gate.recognize input.gds > candidates.json
rustc --edition 2021 -O native/analog.rs -o /tmp/analog
export ANALOG_SOLVER=/tmp/analog
python scripts/analog_preview.py examples/analog_joint.yaml
python scripts/analog_scale.py
python -Werror -m unittest discover -s tests
```

识别器读取 SKY130 单顶层 GDS，递归展开几何。taps 给出体区、接触数、网络编号和孔洞数，rings 为 taps 的下标。
devices 依次为体区、沟道横纵尺寸、栅极网络、两个扩散端网络和两倍中心坐标。pairs、centroids 给出共享节点和两组器件索引。
网络编号仅在本次提取内有效。候选需人工或原理图确认，未自动写入修复场景。

ANALOG_SOLVER 指向受信任的本地可执行文件。配置后，Python 将每条规则及间距约束编译为局部可行表，Rust 每次赋值只检查刚获得完整输入的表，按当前代价下界剪枝。成功解须再次通过完整检查。未配置时保留穷举对照。仍限制十万组合，单条高度耦合规则的制表成本可达到完整域大小。
[复测记录及识别边界](benchmarks/p22.md)

### P2.3 真实模拟单元的匹配预览与常驻求解

沿用 P2.2 的 ANALOG_SOLVER。按[输入清单](benchmarks/p23.md)准备三个 GDS 文件。

```sh
python scripts/matching_replay.py /path/to/fixtures
python scripts/worker_bench.py
```

gate.matching.project 将提取到的等指数组或左右对称候选转换为整数矩形约束，保留其他沟道作为障碍。replay 对首指注入水平扰动，要求精确回到原位置。该预览只验证沟道位置，不直接编辑扩散、多晶硅、接触或布线。
使用 with AnalogWorker(binary) as worker 管理单一顺序调用者，solve(scene, worker) 复用进程，每帧重新构造求解状态。
scripts/mixed.py 新增 stage_ms，原有 ms 覆盖范围保持不变。

### P2.4 参考版图引导的整器件恢复

使用 [ota5t 固定版本](https://github.com/mole99/sky130_leo_ip__ota5t/tree/7c2cd7a68db53ce5ba928d368c51bcd770df820c) 的 gds 与 xschem 目录。安装 KLayout 和 networkx，OTA_ROOT 指向该仓库根目录。

```sh
export OTA_ROOT=/path/to/sky130_leo_ip__ota5t
python -m unittest discover -s tests -p test_device_eco.py
python -m gate.device_eco "$OTA_ROOT/gds/sky130_leo_ip__ota5t.gds" shifted.gds "$OTA_ROOT/xschem/sky130_leo_ip__ota5t.sch" restored.gds
```

比较参考和当前层级自动定位唯一平移的 nfet 或 pfet 实例。同步平移器件内部所有层及其包围盒完全包含的顶层 vias_gen 标量实例。默认 5 DBU 网格、曼哈顿位移预算 500 DBU，要求参考版图和输出均通过受限 MOS LVS，且输出与参考精确一致。目标文件必须不存在。详见[验证范围与实测](benchmarks/p24.md)。

### P2.5 无参考输入行对齐、Bandgap 网表对照与求解计时

使用 P2.4 的 OTA_ROOT。输入为受扰 GDS、Xschem、全新输出路径、可动行及固定行。示例使用单引号保护 master 名中的美元符号。

```sh
python -m gate.align shifted.gds "$OTA_ROOT/xschem/sky130_leo_ip__ota5t.sch" aligned.gds nfet 'nfet$2'
export BGR_ROOT=/path/to/sky130-bandgap/layout/bandgap-core/reports/20260923-070209-dbd57a9
python -m gate.bandgap "$BGR_ROOT"
python -Werror -m unittest discover -s tests
```

BGR_ROOT 取 [固定输入目录](https://github.com/2AMLogic/sky130-bandgap/tree/d795fef3907342171d6e48d5eb6cb946be63eb60/layout/bandgap-core/reports/20260923-070209-dbd57a9)。依赖 KLayout、NetworkX。mixed.py 在原计时内记录分项与 Python 进程 CPU 时间。见[结果与边界](benchmarks/p25.md)。

### P2.6 自动定位 OTA 行及从 GDS 提取 Bandgap

沿用 P2.4 的 OTA_ROOT 与 P2.5 的 BGR_ROOT。按 P1.6 重新构建 rect-check，新增协议要求 Python 与 Rust 同步更新。

```sh
python -m gate.align shifted.gds "$OTA_ROOT/xschem/sky130_leo_ip__ota5t.sch" aligned.gds
python -m gate.raw_bgr "$BGR_ROOT/bandgap_core_routed.gds" "$BGR_ROOT/reference.spice"
python -Werror -m unittest discover -s tests
```

省略行名时按顶层 M1 与实例内焊盘对齐关系推断移动对象；仍可按 P2.5 手动指定两行。Bandgap 只读取 GDS 和原理图参考，使用该样本的器件模型参数，输出未接至 M1 的标记坐标。详见[验证范围](benchmarks/p26.md)。

### P2.7 双行二维对齐、标记归类与布线估算

按 P1.6 重新编译 rect-check。沿用 OTA_ROOT 和 BGR_ROOT。

```sh
python -m gate.planar shifted.gds "$OTA_ROOT/xschem/sky130_leo_ip__ota5t.sch" aligned.gds
python -m gate.markers "$BGR_ROOT"
python -m gate.wire_rc aligned.gds
```

planar 对固定布线下的两行独立计算平移，不读干净版图。markers 要求原报告中的生成器 JSON。wire_rc 给出端口金属长度代理和集总 RC 估计。[实测与限制](benchmarks/p27.md)
