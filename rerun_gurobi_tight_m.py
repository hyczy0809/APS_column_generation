"""仅用紧 Big-M 重跑弧模型，保留输入文件中的列生成结果。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arc_model import solve_arc_model


def percent_gap(left, right, denominator):
    if left is None or right is None or denominator in (None, 0):
        return None
    return abs(left - right) / abs(denominator) * 100.0


def rerun(
    source_result: Path,
    output_result: Path,
    instance_dir: Path,
    log_dir: Path,
    time_limit: float,
) -> None:
    payload = json.loads(source_result.read_text(encoding="utf-8"))
    payload.setdefault("policy", {})["gurobi_time_limit_seconds"] = time_limit
    payload["policy"]["arc_time_bound_strategy"] = (
        "machine_load_job_eligibility_and_exact_completion"
    )
    output_result.parent.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    for row in payload["results"]:
        instance_path = instance_dir / row["instance"]
        if not instance_path.exists():
            raise FileNotFoundError(instance_path)
        log_file = log_dir / f"{instance_path.stem}.log"
        print(f"Tight-M Gurobi: {instance_path.name}", flush=True)
        arc = solve_arc_model(
            instance_path,
            time_limit=time_limit,
            output_flag=0,
            log_file=log_file,
        )
        cg = row["column_generation"]
        row["arc_gurobi"] = arc
        row["objective_difference"] = (
            None
            if cg.get("objective") is None or arc.get("objective") is None
            else float(cg["objective"] - arc["objective"])
        )
        row["objective_gap_percent"] = percent_gap(
            arc.get("objective"), cg.get("objective"), cg.get("objective")
        )
        row["cg_to_best_bound_gap_percent"] = percent_gap(
            cg.get("objective"), arc.get("best_bound"), cg.get("objective")
        )
        output_result.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            f"  status={arc['status']} obj={arc['objective']} "
            f"bound={arc['best_bound']} time={arc['runtime_seconds']:.3f}s",
            flush=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-result", required=True)
    parser.add_argument("--output-result", required=True)
    parser.add_argument("--instance-dir", required=True)
    parser.add_argument("--log-dir", required=True)
    parser.add_argument("--time-limit", type=float, default=1800.0)
    args = parser.parse_args()
    rerun(
        Path(args.source_result),
        Path(args.output_result),
        Path(args.instance_dir),
        Path(args.log_dir),
        args.time_limit,
    )


if __name__ == "__main__":
    main()
