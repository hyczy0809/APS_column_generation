"""每次增加 15 个工件，直至连续若干 Gurobi 算例在时限内未证最优。"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
from pathlib import Path

import gurobipy as gp

from arc_model import DEFAULT_TIME_LIMIT_SECONDS, solve_arc_model
from generate_instances import build_instance
from main import run as run_column_generation


def percent_gap(left, right, denominator):
    if left is None or right is None or denominator in (None, 0):
        return None
    return abs(left - right) / abs(denominator) * 100.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-jobs", type=int, default=15)
    parser.add_argument("--step", type=int, default=15)
    parser.add_argument("--jobs-per-machine", type=float, default=4.0)
    parser.add_argument(
        "--eligible-machines-per-job", type=int, default=4,
        help="每个工件的兼容机器数；校准实验默认 4，避免定价子问题被切成约 6 工件的小块",
    )
    parser.add_argument(
        "--time-limit", type=float, default=DEFAULT_TIME_LIMIT_SECONDS,
        help=f"每个弧模型实例的 Gurobi 时限（秒），默认 {DEFAULT_TIME_LIMIT_SECONDS:.0f}",
    )
    parser.add_argument("--consecutive-timeouts", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20260812)
    parser.add_argument("--instance-dir", default="instances/progressive")
    parser.add_argument("--result-file", default="results/progressive_benchmark_results.json")
    parser.add_argument("--log-dir", default="results/gurobi_logs")
    parser.add_argument("--max-jobs", type=int, default=None,
                        help="可选安全上限；默认一直运行到满足停止条件")
    args = parser.parse_args()

    instance_dir = Path(args.instance_dir)
    result_file = Path(args.result_file)
    log_dir = Path(args.log_dir)
    instance_dir.mkdir(parents=True, exist_ok=True)
    result_file.parent.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "environment": {
            "python": platform.python_version(),
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "gurobi": ".".join(map(str, gp.gurobi.version())),
        },
        "policy": {
            "start_jobs": args.start_jobs,
            "step": args.step,
            "jobs_per_machine": args.jobs_per_machine,
            "eligible_machines_per_job": args.eligible_machines_per_job,
            "gurobi_time_limit_seconds": args.time_limit,
            "stop_after_consecutive_nonoptimal": args.consecutive_timeouts,
        },
        "results": [],
    }

    consecutive_nonoptimal = 0
    jobs = args.start_jobs
    while consecutive_nonoptimal < args.consecutive_timeouts:
        if args.max_jobs is not None and jobs > args.max_jobs:
            break
        machines = max(2, math.ceil(jobs / args.jobs_per_machine))
        instance_path = instance_dir / f"instance_{jobs:03d}j_{machines:03d}m.json"
        instance_reused = instance_path.exists()
        if not instance_reused:
            data = build_instance(
                jobs,
                machines,
                args.seed + jobs,
                eligible_machines_per_job=args.eligible_machines_per_job,
            )
            instance_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        else:
            data = json.loads(instance_path.read_text(encoding="utf-8"))

        actual_eligibility_counts = []
        for job in data["Jobs"]:
            eligible_machines = set()
            for operation in job.get("Operations", []):
                eligible_machines.update(operation.get("Processing Time", {}).keys())
            actual_eligibility_counts.append(len(eligible_machines))

        print(f"Running {jobs} jobs / {machines} machines", flush=True)
        cg = run_column_generation(str(instance_path))
        cg.pop("algorithm_log", None)
        log_file = log_dir / f"{instance_path.stem}.log"
        arc = solve_arc_model(
            str(instance_path), time_limit=args.time_limit,
            output_flag=0, log_file=log_file,
        )
        cg_obj = cg.get("objective")
        arc_obj = arc.get("objective")
        best_bound = arc.get("best_bound")
        row = {
            "instance": instance_path.name,
            "jobs": jobs,
            "machines": machines,
            "instance_reused": instance_reused,
            "actual_eligible_machines_per_job": {
                "minimum": min(actual_eligibility_counts),
                "maximum": max(actual_eligibility_counts),
                "average": sum(actual_eligibility_counts) / len(actual_eligibility_counts),
            },
            "arc_gurobi": arc,
            "column_generation": cg,
            "objective_gap_percent": percent_gap(arc_obj, cg_obj, cg_obj),
            "cg_to_best_bound_gap_percent": percent_gap(cg_obj, best_bound, cg_obj),
        }
        payload["results"].append(row)
        result_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        if arc["status"] == "OPTIMAL":
            consecutive_nonoptimal = 0
        else:
            consecutive_nonoptimal += 1
        print(
            f"status={arc['status']} obj={arc_obj} bound={best_bound} "
            f"runtime={arc['runtime_seconds']:.3f}s consecutive_nonoptimal={consecutive_nonoptimal}",
            flush=True,
        )
        jobs += args.step

    payload["stop_reason"] = (
        f"连续 {consecutive_nonoptimal} 个算例未在 {args.time_limit:.0f}s 内证明最优"
        if consecutive_nonoptimal >= args.consecutive_timeouts
        else "达到 max_jobs 安全上限"
    )
    result_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(result_file)


if __name__ == "__main__":
    main()
