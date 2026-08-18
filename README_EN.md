# APS: Heterogeneous Parallel Machine Scheduling — A Fully Runnable Column Generation vs. Arc-Based MIP Demo

> **To every master's and PhD student: stay healthy, eat well, and sleep well.**
>
> **May this demo help every researcher working alone out there.**

[中文版本](README.md)

---

## 1. Overview

This project studies **unrelated parallel machine scheduling without priorities**: each of the n jobs can be processed by one of its compatible machines (machine-dependent processing times), jobs may be cancelled at a fixed penalty, and the objective is to **minimize total tardiness + cancellation penalties**.

Two exact-solution routes are implemented and compared head-to-head on the same JSON instances:

| Route | Files | Idea |
|---|---|---|
| **Column Generation (CG)** | `CG.py` + `SP.py` | Dantzig–Wolfe decomposition: set-partitioning master LP + labeling-algorithm pricing (shortest-path-style DP) for minimum reduced-cost schedules |
| **Arc-based 3-index MIP** | `arc_model.py` | Arc variables $x_{ij}^k$ (job i immediately followed by j on machine k) + flow conservation + big-M time linking, solved directly by Gurobi branch-and-bound |

Full mathematical formulations are documented in:

- **CG model**: [列生成模型_原Word转写.md](列生成模型_原Word转写.md)
- **Arc model**: [基于弧的三维模型.md](基于弧的三维模型.md)

Further notes: [实验对比报告.md](实验对比报告.md) (in Chinese).

## 2. Completeness: the project runs out of the box

The repository ships with **all code, instances, results, and solver logs**. After cloning, set up the environment (Section 3) and everything below reproduces — no hidden dependencies.

Commands verified on the author's machine:

```bash
python main.py                                      # CG entry: no argument → default instance from config.py
python main.py instances/instance_10j_03m.json      # CG: specified JSON instance, structured JSON metrics
python arc_model.py instances/instance_05j_02m.json # arc-model MIP: solved directly by Gurobi
python -m unittest -v test_column_generation_logic.py  # unit tests: dominance, stopping rules, pricing exactness
python -m unittest -v smoke_test.py                    # smoke test: on the 5j_02m instance CG and MIP must both reach 12.0
```

`smoke_test.py` runs both methods and asserts equal objective values (both 12.0 on the 5-job instance) — a good first self-check after cloning.

## 3. Environment Setup

- **Python 3.12**
- Dependencies in [requirements.txt](requirements.txt): `gurobipy>=11.0,<14.0`, `numpy`, `pandas`

```bash
# 1) Create and activate the virtual environment
python3.12 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 2) Install dependencies
pip install -r requirements.txt

# 3) Verify Gurobi works
python -c "import gurobipy; print(gurobipy.gurobi.version())"
```

**Gurobi license**: the pip-installed gurobipy ships with a size-limited license (cap of 2000 variables / 2000 constraints, no setup required). Every bundled instance stays under this cap — including the 90-job progressive instances (≈1425 variables / 1651 constraints) — so everything runs out of the box; a valid license is only needed if you generate larger instances yourself (free academic licenses: https://www.gurobi.com/academia/ ).

## 4. Quick Start

```bash
# Generate new instances
python generate_instances.py --output-dir instances
python generate_calibrated_instances.py

# Run each method standalone
python main.py instances/instance_10j_03m.json
python arc_model.py instances/instance_10j_03m.json

# Unified benchmark (arc model default time limit 1800 s; override with --arc-time-limit)
python benchmark.py \
  --instance-dir instances \
  --output results/benchmark_results.json \
  --arc-time-limit 1800 \
  --log-dir results/gurobi_logs_tight_m_exact_completion

# Progressive benchmark with growing size (stops after 3 consecutive timeouts)
python progressive_benchmark.py \
  --start-jobs 30 --step 15 --jobs-per-machine 4 \
  --eligible-machines-per-job 4 \
  --time-limit 1800 --consecutive-timeouts 3 \
  --instance-dir instances/progressive \
  --result-file results/progressive_benchmark_results.json \
  --log-dir results/gurobi_logs_tight_m_exact_completion

# Cross-validation by full enumeration set partitioning (small instances)
python full_enum_set_partitioning.py
```

Historical results and complete Gurobi logs live in `results/`.

## 5. Project Structure

```
APS_column_generation/
│
│  ── Core code ─────────────────────────────────────────
├── main.py                       # unified CG entry (optional instance argument, JSON metrics)
├── config.py                     # global config (default instance path, cancel cost, convergence thresholds)
├── problem.py                    # data loading + graph building (currently undirected complete graph) ★
├── job.py / machine.py           # job and machine data classes
├── label.py / schedule.py        # labels (pricing DP states) and schedules (columns)
├── CG.py                         # CG loop: restricted master problem + convergence/stalling logic
├── SP.py                         # pricing subproblem: label extension + dominance ★
├── arc_model.py                  # arc-based 3-index MIP (direct Gurobi solve)
│
│  ── Data & experiments ────────────────────────────────
├── generate_instances.py         # random instance generation
├── generate_calibrated_instances.py
├── benchmark.py                  # unified benchmark of both methods
├── progressive_benchmark.py      # size-growing benchmark
├── rerun_gurobi_tight_m.py       # official rerun with tight horizons + exact completion equalities
├── full_enum_set_partitioning.py # full-enumeration set partitioning (optimality reference)
├── refresh_column_generation_results.py
├── instances/                    # JSON instances (incl. progressive/ and calibrated_160_scale/)
├── results/                      # result JSONs, comparison notes, full Gurobi logs
│
│  ── Docs & tests ──────────────────────────────────────
├── README.md / README_EN.md      # Chinese / English documentation (this file)
├── 列生成模型_原Word转写.md       # CG mathematical model
├── 基于弧的三维模型.md            # arc-based mathematical model
├── 实验对比报告.md
├── test_column_generation_logic.py   # unit tests (dominance, stopping rules, pricing exactness)
├── smoke_test.py                     # end-to-end consistency test
└── requirements.txt
```

Data flow:

```
JSON instance ──► problem.py (load + complete-graph construction)
                        │
           ┌────────────┴─────────────┐
           ▼                          ▼
       CG.py column generation    arc_model.py arc MIP
       ├─ RMP: set-partitioning LP └─ Gurobi branch-and-cut
       └─ SP.py: labeling pricing
           │                          │
           └────────────┬─────────────┘
                        ▼
        benchmark.py / progressive_benchmark.py
                        ▼
           results/ (JSON metrics + logs)
```

## 6. Why the arc model leaves a large gap in Gurobi: slow lower-bound convergence

This is an **inherent property of the big-M family of scheduling MIPs**, not a solver-tuning issue.

**Mechanism**: time-linking constraints in the arc model read
$$S_j \ge C_i - U_i(1-x_{ij}^k).$$
In the LP relaxation, whenever $x_{ij}^k$ is fractional (say 0.5), the right-hand-side term $U_i(1-x_{ij}^k)=U_i/2$ remains large, so the time propagation is essentially neutralized — a "half-selected" arc transmits almost no precedence. The causal chain:

1. the root LP bound is **far below** the integer optimum;
2. each branch-and-bound node improves the LP bound only marginally, so the **lower-bound curve stays nearly flat**;
3. integer feasible solutions (upper bounds) are comparatively easy to find, so gap = (UB − LB)/LB stays high for a long time;
4. at the time limit the solver reports a feasible solution with a large remaining gap.

**Empirical evidence**: Keha, Khowala & Fowler (2009) systematically compared four classical MIP formulations for single-machine scheduling — big-M formulations (completion-time variables F1; assignment/positional-date variables F4) solve their LP relaxations quickly but leave average optimality gaps of **60%–99%** within one hour; the paper states verbatim that these formulations are *"able to solve the LP relaxation much faster but the bounds obtained were not tight enough to converge to the optimal solution within 1 h"*. Formulations with stronger bounds (linear ordering F3) or time-indexed formulations are far faster.

**Why column generation wins**: Dantzig–Wolfe decomposition treats each full machine schedule as a column; the master LP bound is substantially stronger than the arc-model LP relaxation, and many instances converge at (or near) the root node, often with integral solutions (van den Akker et al., 1999; Chen & Powell, 1999). This is exactly the mechanism behind the gap between the two methods in this project — see [实验对比报告.md](实验对比报告.md) for measurements.

## 7. Extension & Customization Guide

### 7.1 Adapting to a VRP-style sparse graph (shrinking the search space)

Currently `build_connections()` in `problem.py` builds an **undirected complete graph** over jobs (any pair may be adjacent), and label extension in `SP.py` reads this adjacency. This maximizes generality but also the search space.

If your problem has VRP-like structure (distance/travel-time limits, only some adjacencies feasible), keep only the feasible arcs:

1. **Graph building in `problem.py`**: replace the complete graph with a sparse adjacency built from problem rules (e.g., distance thresholds, geographic neighborhoods, or time windows pruning `job_pair_dict`);
2. **Label extension in `SP.py`**: the successor logic reads `job_pair_dict[j]`, so it benefits automatically once the graph is sparse — but keep the graph consistent with the dominance rules;
3. If arcs are directed (A→B feasible but B→A not), switch the undirected adjacency to a **directed** structure and adjust the two-way filling of `job_pair_dict` accordingly.

The mathematical models need no change — both the arc formulation and CG pricing are defined over the *set of feasible arcs*, so shrinking the arc set shrinks the solution space.

### 7.2 Extending label attributes: tracking custom cost terms

**If there is any cost term you want to track, just add an attribute to the label file (`label.py`) and update it every time a label is extended.**

For example, if your problem additionally involves setup costs, energy consumption, or transportation distance:

1. add a new attribute in `Label.__init__` (e.g., `setup_cost`);
2. accumulate that cost term at the label-extension point in `SP.py`;
3. the dominance rule automatically accounts for it in pruning — more expensive labels get dominated — with no change to the master problem.

This is one of the core advantages of labeling algorithms over explicitly enumerating whole paths: resources and costs are maintained incrementally during extension, and the dominance rule provides pruning for free.

## 8. Limitations & invitation to collaborate

The author has started working full-time; this repository contains only **simple verification** (both methods match on small-to-medium instances; CG converges with a pricing-optimality certificate). Larger-scale experiments and algorithmic enhancements (stabilization, branch-and-price, cuts, …) remain open.

**Everyone is welcome to fork, branch, and contribute — let's build and discuss together.** Issues and PRs are both welcome.

## 9. References

1. Keha, A.B., Khowala, K., Fowler, J.W. (2009). Mixed integer programming formulations for single machine scheduling problems. *Computers & Industrial Engineering*, 56(1), 357–367. (systematic evidence that big-M formulations have weak bounds / large gaps)
2. van den Akker, J.M., Hoogeveen, J.A., van de Velde, S.L. (1999). Parallel machine scheduling by column generation. *Operations Research*, 47(6), 862–872. (set partitioning + CG with very strong LP bounds)
3. Chen, Z.-L., Powell, W.B. (1999). Solving parallel machine scheduling problems by column generation. *INFORMS Journal on Computing*, 11(1), 78–94. (Dantzig–Wolfe decomposition of the arc formulation into set partitioning)
4. van den Akker, J.M., Hurkens, C.A.J., Savelsbergh, M.W.P. (1996). A time-indexed formulation for single-machine scheduling problems: column generation. Memorandum COSOR 96-14, Eindhoven University of Technology. (time-indexed size issues and the CG remedy)
5. Gurobi support docs: [Restricted license - for non-production use only](https://support.gurobi.com/hc/en-us/articles/29682074018833-What-does-Restricted-license-for-non-production-use-only-mean), [Model too large for size-limited license](https://support.gurobi.com/hc/en-us/articles/360051597492-How-do-I-resolve-a-Model-too-large-for-size-limited-Gurobi-license-error) (2000-variable / 2000-linear-constraint cap of the pip-bundled limited license)
