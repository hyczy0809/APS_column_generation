"""在同一 Python 进程中依次运行列生成和基于弧模型，输出统一结果。"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path

import gurobipy as gp
import numpy as np
import pandas as pd

from arc_model import DEFAULT_TIME_LIMIT_SECONDS, solve_arc_model
from main import run as run_column_generation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance-dir", default="instances")
    parser.add_argument("--output", default="results/benchmark_results.json")
    parser.add_argument(
        "--arc-time-limit", type=float, default=DEFAULT_TIME_LIMIT_SECONDS,
        help=f"每个弧模型实例的 Gurobi 时限（秒），默认 {DEFAULT_TIME_LIMIT_SECONDS:.0f}",
    )
    parser.add_argument("--log-dir", default="results/gurobi_logs")
    args = parser.parse_args()

    instance_dir = Path(args.instance_dir)
    instance_paths = sorted(instance_dir.glob("instance_*j_*m.json"))
    if not instance_paths:
        raise FileNotFoundError(f"未在 {instance_dir} 找到实例。")

    payload = {
        "environment": {
            "python": platform.python_version(),
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "gurobi": ".".join(map(str, gp.gurobi.version())),
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "timing_note": (
            "同一进程顺序执行；CG runtime_seconds 包含初始列、定价、RMP 建模与求解；"
            "arc_gurobi.runtime_seconds 仅为 Gurobi optimize 时间，"
            "arc_gurobi.wall_runtime_seconds 包含 JSON 读取、Python 建模、求解与结果提取。"
        ),
        "results": [],
    }
    for instance_path in instance_paths:
        data = json.loads(instance_path.read_text(encoding="utf-8"))
        print(f"Running {instance_path.name} ...", flush=True)
        cg = run_column_generation(str(instance_path))
        log_file = Path(args.log_dir) / f"{instance_path.stem}.log"
        arc = solve_arc_model(
            str(instance_path), time_limit=args.arc_time_limit,
            output_flag=0, log_file=log_file,
        )
        cg.pop("algorithm_log", None)
        payload["results"].append({
            "instance": instance_path.name,
            "jobs": len(data["Jobs"]),
            "machines": len(data["Machines"]),
            "column_generation": cg,
            "arc_gurobi": arc,
            "objective_difference": (
                None if cg["objective"] is None or arc["objective"] is None
                else float(cg["objective"] - arc["objective"])
            ),
            "objective_gap_percent": (
                None if cg["objective"] in (None, 0) or arc["objective"] is None
                else abs(arc["objective"] - cg["objective"]) / abs(cg["objective"]) * 100.0
            ),
            "cg_to_best_bound_gap_percent": (
                None if cg["objective"] in (None, 0) or arc["best_bound"] is None
                else abs(cg["objective"] - arc["best_bound"]) / abs(cg["objective"]) * 100.0
            ),
        })

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
