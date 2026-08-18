"""基于三维弧变量 x[i,j,k] 的异构并行机调度 Gurobi 模型。"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import gurobipy as gp
from gurobipy import GRB


SOURCE = "__SOURCE__"
SINK = "__SINK__"
DEFAULT_TIME_LIMIT_SECONDS = 1800.0


def load_instance(path: Union[str, Path]) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)
    if not data.get("Machines") or not data.get("Jobs"):
        raise ValueError("实例必须包含非空的 Machines 和 Jobs。")
    return data


def normalize_instance(data: Dict[str, Any]):
    machine_ids = [row["Machine ID"] for row in data["Machines"]]
    job_ids = [row["Job ID"] for row in data["Jobs"]]
    if len(machine_ids) != len(set(machine_ids)) or len(job_ids) != len(set(job_ids)):
        raise ValueError("Machine ID 和 Job ID 必须分别唯一。")

    due = {}
    processing: Dict[Tuple[Any, str], float] = {}
    capable = {machine_id: [] for machine_id in machine_ids}
    for job in data["Jobs"]:
        job_id = job["Job ID"]
        due[job_id] = float(job["Due Time"])
        merged = {}
        for operation in job.get("Operations", []):
            merged.update(operation.get("Processing Time", {}))
        for machine_id, value in merged.items():
            if machine_id not in capable or value is None:
                continue
            value = float(value)
            if math.isfinite(value) and value > 0:
                processing[job_id, machine_id] = value
                capable[machine_id].append(job_id)
        if not any((job_id, machine_id) in processing for machine_id in machine_ids):
            raise ValueError(f"工件 {job_id!r} 没有任何可加工机器。")
    return machine_ids, job_ids, due, processing, capable


def solve_arc_model(
    instance_path: Union[str, Path],
    time_limit: float = DEFAULT_TIME_LIMIT_SECONDS,
    output_flag: int = 0,
    log_file: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    wall_start = time.perf_counter()
    data = load_instance(instance_path)
    machine_ids, job_ids, due, processing, capable = normalize_instance(data)
    start_time = float(data.get("Start Time", 0.0))
    cancel_cost = float(data.get("Cancel Cost", 100000.0))
    # 任一机器上的最晚完工时间不超过“计划开始 + 该机器全部兼容工件的加工时间和”。
    # 旧实现使用所有工件最大加工时间之和作为统一 Big-M；机器较多时会比真实
    # 单机时域大一个数量级，导致极弱的根松弛。这里按机器和工件收紧时域。
    machine_horizon = {
        machine_id: start_time + sum(
            processing[job_id, machine_id] for job_id in capable[machine_id]
        )
        for machine_id in machine_ids
    }
    job_horizon = {
        job_id: max(
            machine_horizon[machine_id]
            for machine_id in machine_ids
            if (job_id, machine_id) in processing
        )
        for job_id in job_ids
    }
    start_upper_bound = dict(job_horizon)
    completion_upper_bound = dict(job_horizon)
    tardiness_upper_bound = {
        job_id: max(0.0, completion_upper_bound[job_id] - due[job_id])
        for job_id in job_ids
    }

    model = gp.Model("arc_based_parallel_machine_scheduling")
    model.Params.OutputFlag = 1
    model.Params.LogToConsole = int(bool(output_flag))
    resolved_log_file = None
    if log_file is not None:
        resolved_log_file = Path(log_file).resolve()
        resolved_log_file.parent.mkdir(parents=True, exist_ok=True)
        model.Params.LogFile = str(resolved_log_file)
    if time_limit <= 0:
        raise ValueError("time_limit 必须为正数。")
    # 无论从 CLI、benchmark 还是其他 Python 模块调用，都强制设置求解时限。
    model.Params.TimeLimit = float(time_limit)

    z = model.addVars(
        [(job_id, machine_id) for (job_id, machine_id) in processing],
        vtype=GRB.BINARY,
        name="z",
    )
    y = model.addVars(job_ids, vtype=GRB.BINARY, name="cancel")
    start = model.addVars(job_ids, lb=0.0, ub=start_upper_bound, name="start")
    completion = model.addVars(
        job_ids, lb=0.0, ub=completion_upper_bound, name="completion"
    )
    tardiness = model.addVars(
        job_ids, lb=0.0, ub=tardiness_upper_bound, name="tardiness"
    )

    arc_keys = []
    for machine_id in machine_ids:
        jobs_k = capable[machine_id]
        arc_keys.extend((machine_id, SOURCE, job_id) for job_id in jobs_k)
        arc_keys.extend(
            (machine_id, first, second)
            for first in jobs_k for second in jobs_k if first != second
        )
        arc_keys.extend((machine_id, job_id, SINK) for job_id in jobs_k)
    x = model.addVars(arc_keys, vtype=GRB.BINARY, name="x")

    model.setObjective(
        gp.quicksum(tardiness[job_id] for job_id in job_ids)
        + cancel_cost * gp.quicksum(y[job_id] for job_id in job_ids),
        GRB.MINIMIZE,
    )

    for job_id in job_ids:
        eligible = [machine_id for machine_id in machine_ids if (job_id, machine_id) in processing]
        model.addConstr(gp.quicksum(z[job_id, k] for k in eligible) + y[job_id] == 1,
                        name=f"assign_or_cancel[{job_id}]")

    for machine_id in machine_ids:
        jobs_k = capable[machine_id]
        source_flow = gp.quicksum(x[machine_id, SOURCE, job_id] for job_id in jobs_k)
        sink_flow = gp.quicksum(x[machine_id, job_id, SINK] for job_id in jobs_k)
        model.addConstr(source_flow == sink_flow, name=f"path_balance[{machine_id}]")
        model.addConstr(source_flow <= 1, name=f"at_most_one_path[{machine_id}]")
        for job_id in jobs_k:
            incoming = gp.quicksum(
                x[machine_id, predecessor, job_id]
                for predecessor in [SOURCE] + [other for other in jobs_k if other != job_id]
            )
            outgoing = gp.quicksum(
                x[machine_id, job_id, successor]
                for successor in [other for other in jobs_k if other != job_id] + [SINK]
            )
            model.addConstr(incoming == z[job_id, machine_id],
                            name=f"incoming[{job_id},{machine_id}]")
            model.addConstr(outgoing == z[job_id, machine_id],
                            name=f"outgoing[{job_id},{machine_id}]")

    # 每个未取消工件恰好分配给一台机器，因此完成时间可以直接用线性等式表达，
    # 无需为每个 (工件, 机器) 组合建立两条 Big-M 联动约束。
    for job_id in job_ids:
        eligible = [
            machine_id
            for machine_id in machine_ids
            if (job_id, machine_id) in processing
        ]
        model.addConstr(
            completion[job_id]
            == start[job_id]
            + gp.quicksum(
                processing[job_id, machine_id] * z[job_id, machine_id]
                for machine_id in eligible
            ),
            name=f"completion_definition[{job_id}]",
        )

    for machine_id in machine_ids:
        jobs_k = capable[machine_id]
        for job_id in jobs_k:
            model.addConstr(
                start[job_id] >= start_time - max(start_time, 0.0)
                * (1 - x[machine_id, SOURCE, job_id]),
                name=f"release[{job_id},{machine_id}]",
            )
        for first in jobs_k:
            for second in jobs_k:
                if first == second:
                    continue
                model.addConstr(
                    start[second] >= completion[first]
                    - completion_upper_bound[first]
                    * (1 - x[machine_id, first, second]),
                    name=f"precedence[{first},{second},{machine_id}]",
                )

    for job_id in job_ids:
        model.addConstr(tardiness[job_id] >= completion[job_id] - due[job_id],
                        name=f"tardiness_def[{job_id}]")
        model.addConstr(start[job_id] <= start_upper_bound[job_id] * (1 - y[job_id]),
                        name=f"cancel_start[{job_id}]")
        model.addConstr(
            completion[job_id] <= completion_upper_bound[job_id] * (1 - y[job_id]),
                        name=f"cancel_completion[{job_id}]")
        model.addConstr(
            tardiness[job_id] <= tardiness_upper_bound[job_id] * (1 - y[job_id]),
                        name=f"cancel_tardiness[{job_id}]")

    model.optimize()
    has_solution = model.SolCount > 0
    status_name = {
        GRB.OPTIMAL: "OPTIMAL",
        GRB.TIME_LIMIT: "TIME_LIMIT",
        GRB.INFEASIBLE: "INFEASIBLE",
        GRB.INTERRUPTED: "INTERRUPTED",
    }.get(model.Status, str(model.Status))
    result: Dict[str, Any] = {
        "solver": "arc_gurobi",
        "instance": str(Path(instance_path).resolve()),
        "status": status_name,
        "objective": float(model.ObjVal) if has_solution else None,
        "best_bound": float(model.ObjBound) if model.IsMIP else None,
        "runtime_seconds": float(model.Runtime),
        "gurobi_runtime_seconds": float(model.Runtime),
        "mip_gap": float(model.MIPGap) if has_solution and model.IsMIP else None,
        "node_count": float(model.NodeCount),
        "variable_count": int(model.NumVars),
        "constraint_count": int(model.NumConstrs),
        "time_bound_strategy": "machine_load_job_eligibility_and_exact_completion",
        "maximum_time_upper_bound": float(max(completion_upper_bound.values())),
        "log_file": str(resolved_log_file) if resolved_log_file else None,
        "cancelled_jobs": [job_id for job_id in job_ids if has_solution and y[job_id].X > 0.5],
        "numerical_quality": {
            "constraint_violation": float(model.ConstrVio) if has_solution else None,
            "bound_violation": float(model.BoundVio) if has_solution else None,
            "integrality_violation": float(model.IntVio) if has_solution else None,
        },
        "schedules": {},
    }
    if has_solution:
        for machine_id in machine_ids:
            first = next((job_id for job_id in capable[machine_id]
                          if x[machine_id, SOURCE, job_id].X > 0.5), None)
            sequence = []
            current = first
            while current is not None:
                sequence.append(current)
                current = next((job_id for job_id in capable[machine_id]
                                if job_id != current and x[machine_id, current, job_id].X > 0.5), None)
            result["schedules"][machine_id] = sequence
        result["job_times"] = {
            str(job_id): {
                "start": float(start[job_id].X),
                "completion": float(completion[job_id].X),
                "tardiness": float(tardiness[job_id].X),
            }
            for job_id in job_ids if y[job_id].X < 0.5
        }
        recomputed_objective = cancel_cost * len(result["cancelled_jobs"])
        for machine_id, sequence in result["schedules"].items():
            completion_time = start_time
            for job_id in sequence:
                completion_time += processing[job_id, machine_id]
                recomputed_objective += max(0.0, completion_time - due[job_id])
        result["recomputed_schedule_objective"] = float(recomputed_objective)
        result["objective_residual"] = float(model.ObjVal - recomputed_objective)
    result["wall_runtime_seconds"] = float(time.perf_counter() - wall_start)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", help="JSON 实例路径")
    parser.add_argument(
        "--time-limit", type=float, default=DEFAULT_TIME_LIMIT_SECONDS,
        help=f"Gurobi 求解时限（秒），默认 {DEFAULT_TIME_LIMIT_SECONDS:.0f}",
    )
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--log-file", help="可选：保存完整 Gurobi 求解日志")
    parser.add_argument("--output", help="可选：将结果写为 JSON")
    args = parser.parse_args()
    result = solve_arc_model(
        args.instance, args.time_limit, int(args.verbose), args.log_file
    )
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
