"""列生成核心数值与标签支配规则回归测试。"""

import itertools
import unittest
from pathlib import Path

from config import Config
from CG import is_small_objective_change
from label import Label
from problem import Problem
from SP import SubProblem


ROOT = Path(__file__).resolve().parent


def make_label(*, node, cost, end_time, visited):
    label = Label(node)
    label.cost = cost
    label.end_time = end_time
    label.visited_jobs = frozenset(visited)
    return label


class LabelDominanceTest(unittest.TestCase):
    def test_lower_cost_but_later_label_does_not_dominate(self):
        cheaper_later = make_label(
            node=3, cost=1.0, end_time=12.0, visited={1, 3}
        )
        expensive_earlier = make_label(
            node=3, cost=2.0, end_time=8.0, visited={1, 3}
        )
        self.assertFalse(cheaper_later.dominate(expensive_earlier))
        self.assertFalse(expensive_earlier.dominate(cheaper_later))

    def test_incomparable_visited_sets_do_not_dominate(self):
        left = make_label(node=3, cost=1.0, end_time=8.0, visited={1, 3})
        right = make_label(node=3, cost=1.0, end_time=8.0, visited={2, 3})
        self.assertFalse(left.dominate(right))
        self.assertFalse(right.dominate(left))

    def test_safe_resource_dominance(self):
        better = make_label(node=3, cost=1.0, end_time=8.0, visited={3})
        worse = make_label(node=3, cost=2.0, end_time=9.0, visited={1, 3})
        self.assertTrue(better.dominate(worse))
        self.assertFalse(worse.dominate(better))


class NumericalRuleTest(unittest.TestCase):
    def test_reduced_cost_tolerance_is_retained(self):
        self.assertEqual(Config.reduced_cost_tolerance, 1e-9)

    def test_five_stalled_rounds_are_required(self):
        self.assertEqual(Config.cg_stall_limit, 5)
        self.assertGreater(Config.cg_objective_epsilon, 0.0)

    def test_small_change_uses_absolute_value_and_strict_epsilon(self):
        epsilon = 1e-6
        self.assertTrue(is_small_objective_change(10.0, 10.0 + 0.5e-6, epsilon))
        self.assertTrue(is_small_objective_change(10.0, 10.0 - 0.5e-6, epsilon))
        self.assertFalse(is_small_objective_change(10.0, 10.0 + 2e-6, epsilon))
        self.assertFalse(is_small_objective_change(10.0, 10.0 - 2e-6, epsilon))
        # 浮点数无法保证 10.0 + 1e-6 的二进制差值恰好等于 1e-6；
        # 用明确越过边界的值测试严格小于关系。
        self.assertFalse(is_small_objective_change(10.0, 10.0 + 1.1 * epsilon, epsilon))


class PricingExactnessTest(unittest.TestCase):
    def test_label_pricing_matches_exhaustive_enumeration(self):
        problem = Problem()
        problem.load_data(ROOT / "instances" / "instance_05j_02m.json")
        problem.build_connections()
        # 令所有非空路径均有足够低的检验数，便于直接比较最优路径。
        for job in problem.job_dict.values():
            job.pi = 100.0 + job.id

        for machine in problem.machine_list:
            pricing = SubProblem(problem, machine_id=machine.id)
            schedules = pricing.solve()
            self.assertTrue(schedules)
            label_best = min(schedule.reduced_cost for schedule in schedules)

            brute_force_best = float("inf")
            capable = sorted(machine.capable_jobs)
            for length in range(1, len(capable) + 1):
                for sequence in itertools.permutations(capable, length):
                    elapsed = problem.start_time
                    reduced_cost = 0.0
                    for job_id in sequence:
                        job = problem.job_dict[job_id]
                        elapsed += job.get_processing_time(machine.id)
                        reduced_cost += max(0.0, elapsed - job.due_time) - job.pi
                    brute_force_best = min(brute_force_best, reduced_cost)

            self.assertAlmostEqual(label_best, brute_force_best, places=9)


if __name__ == "__main__":
    unittest.main()
