"""生成 105–180 工件的完全排序图压力测试数据；不调用求解器。"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from generate_instances import build_instance


JOB_COUNTS = (105, 120, 135, 150, 165, 180)


def profile(data: dict) -> dict:
    machine_ids = [machine["Machine ID"] for machine in data["Machines"]]
    compatible = {machine_id: 0 for machine_id in machine_ids}
    eligibility_counts = []
    for job in data["Jobs"]:
        eligible = set()
        for operation in job["Operations"]:
            eligible.update(operation["Processing Time"])
        eligibility_counts.append(len(eligible))
        for machine_id in eligible:
            compatible[machine_id] += 1
    # 每台机器 m 个可加工工件时：源弧 m、工件弧 m(m-1)、汇弧 m，共 m^2+m。
    arc_binary_count = sum(count * count + count for count in compatible.values())
    return {
        "jobs": len(data["Jobs"]),
        "machines": len(machine_ids),
        "eligible_machines_per_job_min": min(eligibility_counts),
        "eligible_machines_per_job_max": max(eligibility_counts),
        "compatible_jobs_per_machine_min": min(compatible.values()),
        "compatible_jobs_per_machine_average": sum(compatible.values()) / len(compatible),
        "compatible_jobs_per_machine_max": max(compatible.values()),
        "arc_x_binary_count": arc_binary_count,
    }


def generate(output_dir: Path, seed: int, eligibility: int) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "purpose": "105–180 工件完全排序图压力测试；与带时空衔接弧的航班网络不直接等价，尚未运行 Gurobi",
        "seed": seed,
        "step_jobs": 15,
        "eligible_machines_per_job": eligibility,
        "instances": [],
    }
    paths = []
    for jobs in JOB_COUNTS:
        machines = math.ceil(jobs / 4)
        data = build_instance(
            jobs,
            machines,
            seed + jobs,
            eligible_machines_per_job=eligibility,
        )
        path = output_dir / f"instance_{jobs:03d}j_{machines:03d}m.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths.append(path)
        manifest["instances"].append({"file": path.name, **profile(data)})
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="instances/calibrated_160_scale")
    parser.add_argument("--seed", type=int, default=20260814)
    parser.add_argument("--eligible-machines-per-job", type=int, default=4)
    args = parser.parse_args()
    for path in generate(
        Path(args.output_dir), args.seed, args.eligible_machines_per_job
    ):
        print(path)


if __name__ == "__main__":
    main()
