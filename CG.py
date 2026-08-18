import math
import numpy as np
import pandas as pd
from SP import SubProblem
import gurobipy as gp
from gurobipy import GRB
from config import Config
from copy import deepcopy
from problem import Problem
import time
import itertools
import os
import datetime
from collections import defaultdict


def is_small_objective_change(old_obj, new_obj, epsilon):
    """目标绝对变化严格小于 epsilon 时，视为一次未显著改进。"""
    return abs(float(old_obj) - float(new_obj)) < float(epsilon)


class ColumnGeneration(object):
    def __init__(self, problem: Problem):       # 接收一个 Problem 对象
        self.problem = problem
        self.rmp_model = gp.Model()
        self.x_s = None                         # 方案 r 是否被分配给机器 k
        self.y_i = None                         # 工件 i 是否被取消

        self.schedule_id_list = []
        self.schedule_dict = {}
        # job_schedule_dict --> key:job id, value:schedule id集合
        self.job_schedule_dict = {}             # 方案 s 是否包含工件 i, alpha_s^i, 存储每个工件 i 的可行方案

        self.set_partitioning_constraint = {}
        self.machine_constraint = {}
        self.constraint_dual_value = 0
        self.iter = 0
        self.initial_column_count = 0
        self.runtime_seconds = None
        self.metrics = {}
        self.column_signatures = set()
        self.next_schedule_id = 0
        self.pricing_candidates = 0
        self.negative_reduced_cost_candidates = 0
        self.nonpositive_reduced_cost_candidates = 0
        self.duplicate_columns_rejected = 0
        self.pricing_round_history = []
        self.rmp_objective_history = []
        self.stall_rounds = 0
        self.stop_reason = None
        self.pricing_certified = False
        self.lp_objective = None
        self.lp_solution_integral = None
        self.final_mip_solved = False

     # 为所有机器生成初始方案（初始解）
    def gen_init_solution(self):
        s = SubProblem(self.problem)
        schedule_list = s.batch_solve()
        for s in schedule_list:
            signature = self._column_signature(s)
            if signature in self.column_signatures:
                self.duplicate_columns_rejected += 1
                continue
            s.id = self.next_schedule_id
            self.next_schedule_id += 1
            self.schedule_id_list.append(s.id)
            self.schedule_dict[s.id] = s
            self.column_signatures.add(signature)
        self.initial_column_count = len(self.schedule_id_list)

    # 重置主问题模型
    def reset_rmp(self):
        self.rmp_model = gp.Model()
        self.rmp_model.setParam('InfUnbdInfo', 1)
        self.rmp_model.setParam('OutputFlag', 0)
        # 初始化用于存放约束的字典
        self.set_partitioning_constraint = {}
        self.machine_constraint = {}
        self.constraint_dual_value = 0

        # s_id是方案编码，s是方案对象，s.job_list是方案列表
        for s_id, s in self.schedule_dict.items():
            # 更新方案字典，key:real job id, value:包含该工件的 r_id
            for job in s.schedule_list:
                # 检查每个工件的 id 是否都在字典中，如果不存在，就初始化其可行方案集合为一个空集合
                if job.id not in self.job_schedule_dict:
                    self.job_schedule_dict[job.id] = set()
                self.job_schedule_dict[job.id].add(s_id)

        # 重置：未分配机器；对偶值为0；
        for job_if, job in self.problem.job_dict.items():
            job.reset()

    # 求解主问题
    def solve_rmp(self, solve_index="lp"):
        # 重置主问题
        self.reset_rmp()

        if solve_index != "lp":
            self.x_s = self.rmp_model.addVars(self.schedule_id_list,
                                              vtype=GRB.BINARY, name="x_s")
            self.y_i = self.rmp_model.addVars(self.problem.job_id_list, vtype=GRB.BINARY,
                                              name="y_i")
        else:
            self.x_s = self.rmp_model.addVars(self.schedule_id_list,
                                              vtype=GRB.CONTINUOUS, lb=0, name="x_s")
            self.y_i = self.rmp_model.addVars(self.problem.job_id_list, vtype=GRB.CONTINUOUS, lb=0,
                                              name="y_i")

        """set objective"""
        obj_sum = gp.LinExpr(0)
        for s_id, s in self.schedule_dict.items():
            obj_sum.addTerms(s.delay_time, self.x_s[s_id])
        for job_id in self.problem.job_id_list:
            obj_sum.addTerms(self.problem.cancel_cost, self.y_i[job_id])
        self.rmp_model.setObjective(obj_sum, GRB.MINIMIZE)

        """set constraints"""
        # 覆盖约束
        for job_id in self.problem.job_id_list:
            cons_sum = gp.LinExpr()
            if job_id in self.job_schedule_dict:
                for s_id in self.job_schedule_dict[job_id]:
                    cons_sum.addTerms(1.0, self.x_s[s_id])
            cons_sum.addTerms(1.0, self.y_i[job_id])
            self.set_partitioning_constraint[job_id] = self.rmp_model.addConstr((cons_sum == 1),
                                                                          name="set_partitioning_constraint" + str(
                                                                                    job_id))
        cons_list = []

        for machine in self.problem.machine_list:
            machine_id = machine.id
            # 创建线性表达式
            machine_cons_sum = gp.LinExpr()
            # 遍历所有方案，找出属于当前机器的方案
            for s_id, schedule in self.schedule_dict.items():
                if schedule.machine_id == machine_id:
                    machine_cons_sum.addTerms(1.0, self.x_s[s_id])
            # 添加约束（<=1表示每台机器最多选一个方案）
            machine_constraint = self.rmp_model.addConstr(
                (machine_cons_sum <= 1),
                name=f"machine_capacity_{machine_id}"
            )
            self.machine_constraint[machine_id] = machine_constraint
            # 将约束添加到约束列表
            cons_list.append(machine_constraint)

        """solve"""
        self.rmp_model.optimize()
        if Config.write_rmp_debug_model:
            self.rmp_model.write("rmp_model.lp")
        if self.rmp_model.status in (GRB.INF_OR_UNBD, GRB.INFEASIBLE):
            print("问题不可行")
            # 识别不可行约束，并将其写入 rmp_model.ilp 文件中
            if self.rmp_model.status == GRB.INFEASIBLE:
                self.rmp_model.computeIIS()
                self.rmp_model.write("rmp_model.ilp")
        if self.rmp_model.status != GRB.OPTIMAL:
            raise RuntimeError(
                f"RMP 未有效求得最优解，禁止读取目标值或对偶值："
                f"status={self.rmp_model.status}"
            )
        # print("pi---------------------------")

        # 更新对偶变量 pai_ip^1 和 pai_k^2
        if solve_index == "lp":
            job_v_list = []
            for job_id, job_obj in self.problem.job_dict.items():
                job_obj.pi = self.set_partitioning_constraint[job_obj.id].pi
                job_v_list.append(job_obj.pi)
            # print(job_v_list) # debug用的
            cons_v_list = []
            for cons in cons_list:
                self.constraint_dual_value -= cons.pi
                cons_v_list.append(cons.pi)
            # print(cons_v_list)      # debug用的

    # 求解定价子问题
    def solve_price_problem(self):
        solved = False
        round_examined = 0
        round_negative = 0
        round_nonpositive = 0
        round_accepted = 0
        round_duplicates = 0

        # 为每台机器求解子问题
        for machine in self.problem.machine_list:
            s = SubProblem(
                problem=self.problem,
                machine_id=machine.id,
                s_id=self.next_schedule_id,
                constraint_dual_value=-self.machine_constraint[machine.id].pi
            )

            # 求解子问题
            schedule_list = s.solve()
            self.pricing_candidates += s.candidates_examined
            self.negative_reduced_cost_candidates += s.negative_reduced_cost_count
            self.nonpositive_reduced_cost_candidates += s.nonpositive_reduced_cost_count
            round_examined += s.candidates_examined
            round_negative += s.negative_reduced_cost_count
            round_nonpositive += s.nonpositive_reduced_cost_count
            # 将新方案加入主问题
            for s in schedule_list:
                signature = self._column_signature(s)
                if signature in self.column_signatures:
                    self.duplicate_columns_rejected += 1
                    round_duplicates += 1
                    continue
                s.id = self.next_schedule_id
                self.next_schedule_id += 1
                self.schedule_id_list.append(s.id)
                self.schedule_dict[s.id] = s
                self.column_signatures.add(signature)
                round_accepted += 1
                solved = True
        self.pricing_round_history.append({
            "round": len(self.pricing_round_history) + 1,
            "candidates_examined": round_examined,
            "negative_reduced_cost_candidates": round_negative,
            "nonpositive_reduced_cost_candidates": round_nonpositive,
            "accepted_unique_columns": round_accepted,
            "duplicate_columns_rejected": round_duplicates,
        })
        print("sp solved:", solved)

        return solved

    def solve(self):
        # 生成初始可行解——求解主问题——求解定价子问题——列生成收敛的时候求解MIP
        solve_start = time.perf_counter()
        self.gen_init_solution()
        self.solve_rmp()
        self.rmp_obj = self.rmp_model.objVal
        self.rmp_objective_history = [float(self.rmp_obj)]
        print("obj:", self.rmp_model.objVal)
        if self.rmp_model.status == GRB.INFEASIBLE:
            print("rmp infeasible")
            self.rmp_model.computeIIS()
            self.rmp_model.write("master.ilp")
            self.runtime_seconds = time.perf_counter() - solve_start
            return False
        # 允许零检验数列进入；连续 Config.cg_stall_limit 轮目标绝对变化
        # 严格小于 epsilon 时保护性停止。该停止不代表已获得定价最优性证书。
        while True:
            if not self.solve_price_problem():
                last_round = self.pricing_round_history[-1]
                if last_round["negative_reduced_cost_candidates"] == 0:
                    self.stop_reason = "no_negative_reduced_cost_column"
                    self.pricing_certified = True
                else:
                    self.stop_reason = "negative_reduced_cost_columns_all_duplicates"
                break
            previous_obj = self.rmp_obj
            self.solve_rmp()
            print("obj:", self.rmp_model.objVal)
            self.iter += 1
            self.rmp_obj = self.rmp_model.objVal
            self.rmp_objective_history.append(float(self.rmp_obj))
            improvement = float(previous_obj - self.rmp_obj)
            absolute_change = abs(improvement)
            if is_small_objective_change(
                previous_obj, self.rmp_obj, Config.cg_objective_epsilon
            ):
                self.stall_rounds += 1
            else:
                self.stall_rounds = 0
            self.pricing_round_history[-1]["rmp_objective_before"] = float(previous_obj)
            self.pricing_round_history[-1]["rmp_objective_after"] = float(self.rmp_obj)
            self.pricing_round_history[-1]["objective_improvement"] = improvement
            self.pricing_round_history[-1]["absolute_objective_change"] = absolute_change
            self.pricing_round_history[-1]["stall_rounds"] = self.stall_rounds
            if self.stall_rounds >= Config.cg_stall_limit:
                # 若本轮已无负检验数，只是还加入了新的零检验数列，
                # 再做一轮定价以获取“无负列”证书，不在证书前直接退出。
                # 只有达到保护阈值时仍存在负检验数候选，才未认证停止。
                if self.pricing_round_history[-1]["negative_reduced_cost_candidates"] > 0:
                    self.stop_reason = "stall_limit_reached_before_pricing_certificate"
                    break

        self.lp_objective = float(self.rmp_obj)
        self.lp_solution_integral = self.is_int_solution()
        if not self.lp_solution_integral:
            self.final_mip_solved = True
            self.solve_rmp(solve_index="MIP")
            self.rmp_obj = self.rmp_model.objVal
        self.runtime_seconds = time.perf_counter() - solve_start
        self.metrics = self.get_metrics()
        self.print_int_solution()
        return self.metrics

    def _column_signature(self, schedule):
        return (schedule.machine_id, tuple(job.id for job in schedule.schedule_list))

    def get_metrics(self):
        all_signatures = [self._column_signature(s) for s in self.schedule_dict.values()]
        generated_schedules = list(self.schedule_dict.values())[self.initial_column_count:]
        generated_signatures = [self._column_signature(s) for s in generated_schedules]
        cancelled_jobs = [
            job_id for job_id in self.problem.job_id_list
            if self.y_i is not None and self.y_i[job_id].x > 0.9
        ]
        return {
            "solver": "column_generation",
            "status": "OPTIMAL_RESTRICTED_MASTER" if self.rmp_model.status == GRB.OPTIMAL else str(self.rmp_model.status),
            "objective": float(self.rmp_model.ObjVal),
            "runtime_seconds": float(self.runtime_seconds or 0.0),
            "iterations": int(self.iter),
            "initial_columns": int(self.initial_column_count),
            "generated_columns": int(len(generated_signatures)),
            "unique_generated_columns": int(len(set(generated_signatures))),
            "duplicate_generated_columns": int(len(generated_signatures) - len(set(generated_signatures))),
            "total_columns": int(len(all_signatures)),
            "unique_total_columns": int(len(set(all_signatures))),
            "pricing_candidates_examined": int(self.pricing_candidates),
            "negative_reduced_cost_candidates": int(self.negative_reduced_cost_candidates),
            "nonpositive_reduced_cost_candidates": int(self.nonpositive_reduced_cost_candidates),
            "maximum_accepted_reduced_cost": max(
                (s.reduced_cost for s in generated_schedules if s.reduced_cost is not None),
                default=None,
            ),
            "duplicate_columns_rejected": int(self.duplicate_columns_rejected),
            "pricing_round_history": self.pricing_round_history,
            "rmp_objective_history": self.rmp_objective_history,
            "objective_epsilon": Config.cg_objective_epsilon,
            "stall_limit": Config.cg_stall_limit,
            "stall_rounds_at_stop": self.stall_rounds,
            "stop_reason": self.stop_reason,
            "pricing_certified": self.pricing_certified,
            "lp_objective": self.lp_objective,
            "lp_solution_integral": self.lp_solution_integral,
            "final_mip_solved": self.final_mip_solved,
            "cancelled_jobs": cancelled_jobs,
        }

    # 检查解是否都是整数
    def is_int_solution(self):
        for s_id in self.schedule_id_list:
            if abs(self.x_s[s_id].x - round(self.x_s[s_id].x)) > 1e-6:
                return False
        for job_id in self.problem.job_id_list:
            if abs(self.y_i[job_id].x - round(self.y_i[job_id].x)) > 1e-6:
                return False
        return True

    def print_int_solution(self):
        print("final inter solution:", self.rmp_obj)
        machine_num = 0

        # 输出分配方案的详细信息
        for s_id in self.schedule_id_list:
            s = self.schedule_dict[s_id]
            if self.x_s[s_id].x > 0.9:
                machine_num += 1
                s_ids = []
                for f in s.schedule_list:
                    s_ids.append(s.id)
                s.print_schedule()

        # 输出被取消的工件信息
        cancelled_machine_list = []
        for job_id in self.problem.job_id_list:
            if self.y_i[job_id].x > 0.9:
                cancelled_machine_list.append(job_id)

        print("迭代次数:", self.iter)
        print("生成列的数量:", len(self.schedule_id_list) - len(self.problem.machine_list))
        print("机器数量:", machine_num)
        print("取消工件的列表:", cancelled_machine_list)
        print("取消工件的数量:", len(cancelled_machine_list))
        print("目标函数:", self.rmp_model.ObjVal)



