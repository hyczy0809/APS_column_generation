# APS: 异构并行机调度 —— 列生成 与 基于弧的三维 MIP 的完整可运行对比 Demo

> **祝各位硕博生：身体健康，好好吃饭，睡个好觉。**
>
> **希望这份 demo 可以帮助到每一位孤军奋战的研究者。**

[English Version](README_EN.md)

---

## 1. 项目简介

本项目研究**无优先级的异构并行机调度**：n 个工件可由若干兼容机器中的一台加工（加工时间依机器而异），允许以固定惩罚取消工件，目标为**最小化总拖期 + 取消惩罚**。

项目在同一套 JSON 算例上实现了两种精确求解路线并直接对比：

| 路线 | 实现 | 思路 |
|---|---|---|
| **列生成（CG）** | `CG.py` + `SP.py` | Dantzig–Wolfe 分解：主问题为集划分 LP，定价子问题用标签算法（最短路式 DP）求最小检验数方案 |
| **基于弧的三维 MIP** | `arc_model.py` | 弧变量 $x_{ij}^k$（机器 k 上 i 紧接 j）+ 流守恒 + big-M 时间衔接，直接交给 Gurobi 分支求解 |

两个数学模型的完整公式分别见：

- **列生成模型**：[列生成模型_原Word转写.md](列生成模型_原Word转写.md)
- **弧三维模型**：[基于弧的三维模型.md](基于弧的三维模型.md)

更多细节见 [实验对比报告.md](实验对比报告.md)。

## 2. 完整性声明：本项目可直接运行

仓库包含**全部代码、算例、结果与求解日志**，克隆后按第 3 节建好环境即可复现，无隐藏依赖。

已在本机验证通过的命令：

```bash
python main.py                                      # 列生成入口：不传参数则用 config.py 的默认算例
python main.py instances/instance_10j_03m.json      # 列生成：指定 JSON 算例，输出统一 JSON 指标
python arc_model.py instances/instance_05j_02m.json # 弧模型 MIP：直接交给 Gurobi
python -m unittest -v test_column_generation_logic.py  # 单元测试：支配规则、终止准则、定价精确性
python -m unittest -v smoke_test.py                    # 冒烟测试：5j_02m 算例上 CG 与 MIP 目标必须同为 12.0
```

`smoke_test.py` 会同时跑两种方法并断言目标值相等（5 工件算例均为 12.0），可作为克隆后的第一道自检。

## 3. 环境配置

- **Python 3.12**（项目按 3.12 开发验证）
- 依赖见 [requirements.txt](requirements.txt)：`gurobipy>=11.0,<14.0`、`numpy`、`pandas`

```bash
# 1) 创建并启用虚拟环境
python3.12 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 2) 安装依赖
pip install -r requirements.txt

# 3) 验证 Gurobi 可用
python -c "import gurobipy; print(gurobipy.gurobi.version())"
```

**Gurobi 许可证**：pip 安装的 gurobipy 自带规模受限许可证（上限 2000 变量 / 2000 约束，无需任何配置）。本仓库全部算例的模型规模都在上限之内——含 90 工件渐进算例（约 1425 变量 / 1651 约束）——开箱即可求解；仅当自行生成更大算例时才需要有效许可证（学术许可可免费申请：https://www.gurobi.com/academia/ ）。

## 4. 快速开始

```bash
# 生成新算例
python generate_instances.py --output-dir instances
python generate_calibrated_instances.py

# 两种方法单独运行
python main.py instances/instance_10j_03m.json
python arc_model.py instances/instance_10j_03m.json

# 统一基准测试（默认弧模型限时 1800 秒，可用 --arc-time-limit 覆盖）
python benchmark.py \
  --instance-dir instances \
  --output results/benchmark_results.json \
  --arc-time-limit 1800 \
  --log-dir results/gurobi_logs_tight_m_exact_completion

# 递增规模的渐进基准（连续 3 个实例超时即停）
python progressive_benchmark.py \
  --start-jobs 30 --step 15 --jobs-per-machine 4 \
  --eligible-machines-per-job 4 \
  --time-limit 1800 --consecutive-timeouts 3 \
  --instance-dir instances/progressive \
  --result-file results/progressive_benchmark_results.json \
  --log-dir results/gurobi_logs_tight_m_exact_completion

# 小算例最优性交叉验证：全枚举集划分
python full_enum_set_partitioning.py
```

历史结果与 Gurobi 完整日志见 `results/`。

## 5. 项目结构

```
APS_column_generation/
│
│  ── 核心代码 ──────────────────────────────────────────
├── main.py                       # 列生成统一入口（可选实例参数，输出 JSON 指标）
├── config.py                     # 全局配置（默认算例路径、取消成本、收敛阈值）
├── problem.py                    # 数据加载 + 图构建（当前为无向完全图）★
├── job.py / machine.py           # 工件、机器数据类
├── label.py / schedule.py        # 标签（定价 DP 状态）与方案（列）
├── CG.py                         # 列生成主流程：受限主问题 RMP + 收敛/停滞判定
├── SP.py                         # 定价子问题：标签扩展 + 支配 ★
├── arc_model.py                  # 基于弧的三维 MIP（Gurobi 直接求解）
│
│  ── 数据与实验 ────────────────────────────────────────
├── generate_instances.py         # 随机算例生成
├── generate_calibrated_instances.py
├── benchmark.py                  # 两方法统一基准
├── progressive_benchmark.py      # 递增规模基准
├── rerun_gurobi_tight_m.py       # 紧时域 + 完工时间精确等式的正式重跑
├── full_enum_set_partitioning.py # 全枚举集划分（小算例最优性参照）
├── refresh_column_generation_results.py
├── instances/                    # JSON 算例（含 progressive/ 与 calibrated_160_scale/）
├── results/                      # 结果 JSON、对比 md、Gurobi 完整日志
│
│  ── 文档与测试 ────────────────────────────────────────
├── README.md / README_EN.md      # 中英文说明（本文件）
├── 列生成模型_原Word转写.md       # 列生成数学模型
├── 基于弧的三维模型.md            # 弧三维数学模型
├── 实验对比报告.md
├── test_column_generation_logic.py   # 单元测试（支配规则、终止准则、定价精确性）
├── smoke_test.py                     # 端到端一致性测试
└── requirements.txt
```

数据流：

```
JSON 算例 ──► problem.py（加载 + 完全图构建）
                    │
       ┌────────────┴─────────────┐
       ▼                          ▼
   CG.py 列生成                arc_model.py 弧三维 MIP
   ├─ RMP：集划分 LP（Gurobi）   └─ Gurobi 分支切割直接求解
   └─ SP.py：标签算法定价
       │                          │
       └────────────┬─────────────┘
                    ▼
      benchmark.py / progressive_benchmark.py
                    ▼
         results/（JSON 指标 + 日志）
```

## 6. 为什么 Gurobi 直接求解弧模型 gap 很大：下界收敛慢

这是 big-M 类调度 MIP 的**模型族固有特性**，不是求解器调参问题。

**机理**：弧模型的时间衔接约束形如
$$S_j \ge C_i - U_i(1-x_{ij}^k)$$
在 LP 松弛中，一旦 $x_{ij}^k$ 取分数值（例如 0.5），右端的 $U_i(1-x_{ij}^k)=U_i/2$ 仍然很大，时间传播约束几乎被"对冲"掉——机器"半选"一条弧时，先后关系基本不传递。后果链条：

1. 根节点 LP 松弛界**远低于**整数最优值；
2. 分支定界每个节点的 LP 界提升极其有限，**下界曲线几乎平坦**；
3. 上界（整数可行解）相对容易找到，于是 gap = (UB − LB)/LB 长期高位徘徊；
4. 到达时间限时呈现"有大 gap 的可行解"。

**文献实证**：Keha, Khowala & Fowler (2009) 对单机调度四种经典 MIP 模型做了系统计算对比——big-M 类模型（完工时间变量 F1、位置分配变量 F4）虽然 LP 松弛解得快，但 1 小时内的平均最优性 gap 高达 **60%–99%**；原文明确指出这类模型 *"able to solve the LP relaxation much faster but the bounds obtained were not tight enough to converge to the optimal solution within 1 h"*（LP 解得快但界不够紧、1 小时内收敛不到最优）。而界更强的模型（线性排序 F3）或时间指标模型则快得多。

**列生成为什么快**：通过 Dantzig–Wolfe 分解，把"一台机器上的整条排产"作为一列，RMP 的 LP 界显著强于弧模型的 LP 松弛，大量实例在根节点附近即收敛甚至直接得到整数解（van den Akker et al., 1999; Chen & Powell, 1999）。这正是本项目两种方法拉开差距的根本原因，实测对比见 [实验对比报告.md](实验对比报告.md)。

## 7. 扩展与定制指南

### 7.1 改造为 VRP 风格的稀疏图（缩减解空间）

当前 `problem.py` 的 `build_connections()` 为工件两两建立**无向完全图**（任意工件对都可相邻），标签扩展时在 `SP.py` 中读取该邻接结构。通用性最强，但解空间也最大。

如果你的问题带 VRP 式的结构（如距离/行驶时间限制、邻接只有部分弧可行），可以**只保留可行弧**进一步缩减解空间：

1. **`problem.py` 的图构建模块**：把完全图改为按问题规则生成稀疏邻接（例如按距离阈值、地理邻接或时间窗裁剪 `job_pair_dict` 中的连接）；
2. **`SP.py` 的标签扩展**：同步修改后继工件的取数逻辑（标签扩展从 `job_pair_dict[j]` 取可行后继，图变稀疏后此处自动受益，但需要保证新图结构与支配规则一致）；
3. 若弧带方向（如 A→B 可行而 B→A 不可行），把无向邻接改为**有向**结构并相应调整 `job_pair_dict` 的双向填充逻辑。

数学模型本身不需要变——弧三维模型与列生成定价都定义在"可行弧集合"上，收窄弧集即收窄解空间。

### 7.2 标签属性扩展：自定义成本项的追踪方法

**如果有想追踪的成本项，直接在标签文件（`label.py`）里加属性，每次标签拓展的时候更新该属性即可。**

例如你的问题额外涉及换型成本、能耗或运输距离，只需：

1. 在 `Label.__init__` 中新增一个属性（如 `setup_cost`）；
2. 在 `SP.py` 标签扩展处累加该成本项；
3. 支配规则自动把它纳入剪枝——成本更高的标签会被支配掉，无需改动主问题结构。

这也是标签算法相对于"整段路径显式枚举"的核心优势之一：资源与成本随扩展增量维护，支配规则免费提供剪枝。

## 8. 局限与协作邀请

作者目前已工作，本仓库只做了**简单验证**（小中规模算例上两方法目标一致、列生成收敛带定价最优性证书），更大规模、更全面实验与算法增强（稳定化、分支定价、cut 等）都还有空间。

**欢迎大家 fork / 切分支更新，一起交流。** Issue 和 PR 均欢迎。

## 9. 参考文献

1. Keha, A.B., Khowala, K., Fowler, J.W. (2009). Mixed integer programming formulations for single machine scheduling problems. *Computers & Industrial Engineering*, 56(1), 357–367.（big-M 类模型下界弱、gap 大的系统实证）
2. van den Akker, J.M., Hoogeveen, J.A., van de Velde, S.L. (1999). Parallel machine scheduling by column generation. *Operations Research*, 47(6), 862–872.（集划分 + 列生成，LP 界极强）
3. Chen, Z.-L., Powell, W.B. (1999). Solving parallel machine scheduling problems by column generation. *INFORMS Journal on Computing*, 11(1), 78–94.（弧模型 Dantzig–Wolfe 分解为集划分）
4. van den Akker, J.M., Hurkens, C.A.J., Savelsbergh, M.W.P. (1996). A time-indexed formulation for single-machine scheduling problems: column generation. Memorandum COSOR 96-14, Eindhoven University of Technology.（时间指标模型规模问题与列生成解法）
5. Gurobi 官方支持文档：[Restricted license - for non-production use only](https://support.gurobi.com/hc/en-us/articles/29682074018833-What-does-Restricted-license-for-non-production-use-only-mean)、[Model too large for size-limited license](https://support.gurobi.com/hc/en-us/articles/360051597492-How-do-I-resolve-a-Model-too-large-for-size-limited-Gurobi-license-error)（pip 自带受限许可证 2000 变量 / 2000 线性约束上限）
