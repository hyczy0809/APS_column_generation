"""全枚举集合划分实验：每台机器枚举全部可行初等序列(排列的所有前缀)为列,
直接建 MIP 给 Gurobi。这正是 CG 主问题的"完整列池"版本。
若 Gurobi 在此模型上秒级证明最优 486, 则证明弧模型慢是公式(松弛)问题,
而非问题本身难或数值问题。
"""
import itertools
import json
import sys
import time

import gurobipy as gp
from gurobipy import GRB


def build_and_solve(instance_path, time_limit=300.0):
    data = json.load(open(instance_path))
    machine_ids = [m["Machine ID"] for m in data["Machines"]]
    proc, due = {}, {}
    capable = {m: [] for m in machine_ids}
    for j in data["Jobs"]:
        due[j["Job ID"]] = float(j["Due Time"])
        for op in j["Operations"]:
            for m, t in op["Processing Time"].items():
                if t is not None and m in capable:
                    proc[(j["Job ID"], m)] = float(t)
                    capable[m].append(j["Job ID"])
    start = float(data.get("Start Time", 0.0))
    cancel = float(data.get("Cancel Cost", 1e5))
    job_ids = [j["Job ID"] for j in data["Jobs"]]

    t0 = time.perf_counter()
    # 枚举列: (机器, 序列, 延误)
    columns = []
    for m in machine_ids:
        jobs = capable[m]
        for k in range(1, len(jobs) + 1):
            for perm in itertools.permutations(jobs, k):
                t = start
                delay = 0.0
                for job_id in perm:
                    t += proc[(job_id, m)]
                    delay += max(0.0, t - due[job_id])
                columns.append((m, perm, delay))
    enum_time = time.perf_counter() - t0

    model = gp.Model("set_partitioning_full_enum")
    model.Params.OutputFlag = 1
    model.Params.TimeLimit = time_limit
    x = model.addVars(len(columns), vtype=GRB.BINARY, name="x")
    y = model.addVars(job_ids, vtype=GRB.BINARY, name="y")
    model.setObjective(
        gp.quicksum(delay * x[c] for c, (_, _, delay) in enumerate(columns))
        + cancel * gp.quicksum(y[j] for j in job_ids), GRB.MINIMIZE)
    job_cols = {j: [] for j in job_ids}
    mach_cols = {m: [] for m in machine_ids}
    for c, (m, perm, _) in enumerate(columns):
        mach_cols[m].append(c)
        for j in perm:
            job_cols[j].append(c)
    for j in job_ids:
        model.addConstr(gp.quicksum(x[c] for c in job_cols[j]) + y[j] == 1)
    for m in machine_ids:
        model.addConstr(gp.quicksum(x[c] for c in mach_cols[m]) <= 1)
    model.optimize()
    print(f"\n实例: {instance_path}")
    print(f"枚举列数: {len(columns)}, 枚举耗时: {enum_time:.1f}s")
    print(f"根松弛/最优: status={model.Status}, obj={model.ObjVal if model.SolCount else None}, "
          f"bound={model.ObjBound}, runtime={model.Runtime:.1f}s, nodes={model.NodeCount}")


if __name__ == "__main__":
    build_and_solve(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 300.0)
