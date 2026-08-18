"""仅重跑列生成，并在不触碰 Gurobi 结果/日志的前提下刷新结果 JSON。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from main import run as run_column_generation


def percent_gap(left, right, denominator):
    if left is None or right is None or denominator in (None, 0):
        return None
    return abs(left - right) / abs(denominator) * 100.0


def refresh(result_file: Path, instance_dir: Path) -> None:
    payload = json.loads(result_file.read_text(encoding="utf-8"))
    for row in payload["results"]:
        instance_path = instance_dir / row["instance"]
        if not instance_path.exists():
            raise FileNotFoundError(instance_path)
        print(f"CG only: {instance_path.name}", flush=True)
        cg = run_column_generation(str(instance_path))
        cg.pop("algorithm_log", None)
        arc = row["arc_gurobi"]  # 原样保留，绝不调用弧模型 Gurobi。
        row["column_generation"] = cg
        row["objective_difference"] = (
            None if cg["objective"] is None or arc["objective"] is None
            else float(cg["objective"] - arc["objective"])
        )
        row["objective_gap_percent"] = percent_gap(
            arc.get("objective"), cg.get("objective"), cg.get("objective")
        )
        row["cg_to_best_bound_gap_percent"] = percent_gap(
            cg.get("objective"), arc.get("best_bound"), cg.get("objective")
        )
    result_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-results", default="results/benchmark_results.json")
    parser.add_argument("--base-instances", default="instances")
    parser.add_argument(
        "--progressive-results", default="results/progressive_benchmark_results.json"
    )
    parser.add_argument("--progressive-instances", default="instances/progressive")
    args = parser.parse_args()
    refresh(Path(args.base_results), Path(args.base_instances))
    refresh(Path(args.progressive_results), Path(args.progressive_instances))


if __name__ == "__main__":
    main()
