"""独立生成由小到大的可复现实验 JSON 实例。"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Union


SCALES = [(5, 2), (8, 3), (10, 3), (15, 4)]
COLORS = ["本色", "白色", "黄色", "蓝色"]


def build_instance(
    job_count: int,
    machine_count: int,
    seed: int,
    eligible_machines_per_job: int | None = None,
) -> dict:
    rng = random.Random(seed)
    machine_ids = [f"Machine_{index:02d}" for index in range(1, machine_count + 1)]
    machines = [
        {
            "Machine ID": machine_id,
            "Hash ID of Machine": f"virtual-machine-{index:02d}",
            "Operations": ["010"],
            "Is Line": False,
            "Setup Costs": {},
            "Transfer Times": {},
        }
        for index, machine_id in enumerate(machine_ids, 1)
    ]

    jobs = []
    for job_id in range(1, job_count + 1):
        primary_index = (job_id - 1) % machine_count
        eligible_indices = {primary_index}
        if eligible_machines_per_job is None:
            # 保留原基础实例生成口径：约一半工件有第二台兼容机器。
            if machine_count > 1 and job_id % 2 == 0:
                eligible_indices.add((primary_index + 1) % machine_count)
        else:
            eligible_count = min(max(1, eligible_machines_per_job), machine_count)
            # 将兼容机器均匀铺开，避免只在相邻机器形成局部小团簇。
            stride = max(1, machine_count // eligible_count)
            offset = 1
            while len(eligible_indices) < eligible_count:
                eligible_indices.add((primary_index + offset * stride) % machine_count)
                offset += 1
        processing_times = {}
        for machine_index in sorted(eligible_indices):
            base = rng.randint(5, 18)
            processing_times[machine_ids[machine_index]] = base + 2 * abs(machine_index - primary_index)
        # 紧交期确保不同排序/分配会产生可观察的拖期，而不是所有目标都退化为 0。
        nominal_completion = 8 + 5 * ((job_id - 1) // machine_count + 1)
        due_time = max(6, nominal_completion + rng.randint(-4, 4))
        jobs.append(
            {
                "Job ID": job_id,
                "Hash ID of Job": f"virtual-job-{job_id:03d}",
                "Operations": [
                    {
                        "Operation": "010",
                        "Prerequisites": [],
                        "Processing Time": processing_times,
                    }
                ],
                "Due Time": due_time,
                "Release Time": 0,
                "color": COLORS[(job_id - 1) % len(COLORS)],
            }
        )

    return {
        "Schema Version": 1,
        "Instance Name": f"virtual_{job_count}j_{machine_count}m",
        "Description": "无优先级异构并行机，总拖期 + 取消惩罚测试实例",
        "Machines": machines,
        "Jobs": jobs,
        "Priorities": {},
        "Start Time": 0,
        "Cancel Cost": 100000,
    }


def generate_all(output_dir: Union[str, Path], seed: int = 20260812):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    manifest = {"seed": seed, "instances": []}
    for offset, (job_count, machine_count) in enumerate(SCALES):
        data = build_instance(job_count, machine_count, seed + offset)
        path = output_dir / f"instance_{job_count:02d}j_{machine_count:02d}m.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths.append(path)
        manifest["instances"].append({
            "file": path.name,
            "jobs": job_count,
            "machines": machine_count,
        })
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="instances")
    parser.add_argument("--seed", type=int, default=20260812)
    args = parser.parse_args()
    for path in generate_all(args.output_dir, args.seed):
        print(path)


if __name__ == "__main__":
    main()
