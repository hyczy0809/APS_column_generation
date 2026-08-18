'''
定义子问题
使用优先队列管理候选标签（Label），以实现高效的方案搜索和生成；
从源点生成初始标签；
根据标签的属性（成本、时间等）生成新标签并判断支配关系；
求解一个子问题，生成满足约束的资源方案 Schedule ；
支持批量求解所有机器的工件方案；
'''
import math
from label import Label
from queue import PriorityQueue
from config import Config
from schedule import Schedule
from problem import Problem

class SubProblem(object):
    # 初始化参数；父类 Problem 提供相关数据信息；s_id 方案的初始 id；
    def __init__(self, problem: Problem, machine_id=None, s_id=0, constraint_dual_value=0):
        self.problem = problem
        self.machine_id = machine_id
        self.label_dict = {}                                # 存储已处理的标签
        self.target_label = PriorityQueue()                 # 优先队列，存储待处理的候选标签
        self.init_solve = False                             # 是否初始求解阶段
        self.s_id = s_id
        self.constraint_dual_value = constraint_dual_value  # pai_j^2
        self.candidates_examined = 0
        self.negative_reduced_cost_count = 0
        self.nonpositive_reduced_cost_count = 0
        # self.machine = self.problem.machine_dict[machine_id]  # 新增
        # self.capable_jobs = self.machine.capable_jobs        # 新增
        # # 初始化连接关系字典
        # self.job_pair_dict = {job_id: [] for job_id in self.capable_jobs}

    # 为所有 machine 能够处理的工件生成初始标签
    def __get_source_label(self):
        label_list = []
        machine = self.problem.machine_dict[self.machine_id]
        capable_jobs = machine.capable_jobs
        # 遍历所有工件
        for job_id, job in self.problem.job_dict.items():
            if job_id in capable_jobs:
                # 初始化标签
                label = Label(job_id)
                # 检查该工件是否有下一个工件，如果没有后续工件则跳过，如果有则获取可行的后续工件列表
                next_jobs = []
                if job_id in self.problem.job_pair_dict:
                    next_jobs = self.problem.job_pair_dict[job_id]

                end_time = self.problem.start_time + job.get_processing_time(self.machine_id)
                delay = max(0, end_time - job.due_time)
                # if delay < 0:
                #     delay = 0
                label.cur_job = job
                label.next_jobs = next_jobs
                label.start_time = self.problem.start_time
                label.end_time = end_time
                label.delay = delay
                label.cost = delay
                if not self.init_solve:                         # 减对偶变量 pai_ip^1
                    label.cost -= job.pi

                label_list.append(label)
        return label_list

    # 使用占优规则筛选未被任何已处理标签支配的标签
    def dominance(self, label_2_compare: Label):
        """保留未被安全占优的标签；成本相同但时间/访问集不同的标签不能误删。"""
        processed_labels = self.label_dict.setdefault(label_2_compare.id, [])
        for item in processed_labels:
            if item.equivalent(label_2_compare) or item.dominate(label_2_compare):
                return False
        self.label_dict[label_2_compare.id] = [
            item for item in processed_labels
            if not label_2_compare.dominate(item)
        ] + [label_2_compare]
        return True

    # 根据当前标签和后继节点形成新的生成新的状态信息和新标签
    def __gen_new_label(self, cur_label, succ_node):
        if succ_node.get_processing_time(self.machine_id) == float('inf'):
            return None
        visited_jobs = cur_label.visited_jobs | {succ_node.id}

        machine = self.problem.machine_dict[self.machine_id]
        capable_jobs = machine.capable_jobs

        # 获取后续工件，要求不能是已访问过的节点，也不能是被分配给其他机器的工件
        next_jobs = []
        if succ_node.id in self.problem.job_pair_dict:
            for job_id in self.problem.job_pair_dict[succ_node.id]:
                if job_id in capable_jobs:
                # if job_id in self.capable_jobs and self.problem.job_dict[job_id].get_processing_time(
                #         self.machine_id) != float('inf'):
                    if job_id not in visited_jobs and not self.problem.job_dict[job_id].assigned_machine:
                        next_jobs.append(job_id)
        # 开始成本与延误计算
        cost = cur_label.cost

        if not self.init_solve:
            cost -= succ_node.pi

        # succ_node 的 delay计算
        start_time = cur_label.end_time
        end_time = start_time + succ_node.get_processing_time(self.machine_id)
        delay = max(0, end_time - succ_node.due_time)
        # if delay < 0:
        #     delay = 0
        cost += delay

        # 初始化新标签
        succ_label = Label(succ_node.id)
        succ_label.pre_label = cur_label                        # 指向当前标签
        succ_label.cur_job_num = cur_label.cur_job_num + 1      # 当前方案中累计工件数量
        succ_label.cur_job = succ_node                          # 当前工件对象
        succ_label.next_jobs = next_jobs                        # 新标签的可能的后续工件列表
        succ_label.cost = cost                                  # 累计成本
        succ_label.delay = delay                                # 新标签的延误时间
        succ_label.start_time = start_time                      # 新标签对应的工件的开始加工时间
        succ_label.end_time = end_time                          # 新标签对应的工件的完成加工时间
        succ_label.visited_jobs = frozenset(visited_jobs)
        return succ_label

    # 反向追踪生成方案
    # cur_label：当前标签，表示方案的末节点状态；v_id：方案唯一标识符
    def gen_resource_schedule(self, cur_label, v_id):
        job_list = []                                           # 存储方案上的工件
        original_cur_label = cur_label
        delay = 0                                               # 初始化延误
        end_time = cur_label.end_time

        while cur_label is not None:
            # 累加每个工件的延误值
            delay += cur_label.delay
            # 添加工件到方案
            job_list.append(self.problem.job_dict[cur_label.id])
            cur_label = cur_label.pre_label
        # 翻转列表，正向排列方案
        job_list.reverse()                                           # 翻转列表，正向排列方案。
        passed_nodes_str = ""
        for job in job_list:
            passed_nodes_str += str(job.id)
        # 创建方案对象
        s = Schedule(v_id)
        s.terminating_label = original_cur_label
        s.delay_time = delay
        s.schedule_list = job_list
        s.end_time = end_time
        s.machine_id = self.machine_id
        return s

    # 为特定的机器找方案
    # 通过标签扩展算法来生成方案，并利用优先队列（PriorityQueue）来选择成本最低的方案
    def solve(self):
        min_pq_label = PriorityQueue()              # 存放未处理标签，按成本升序排列
        label_list = self.__get_source_label()      # 生成初始标签列表，所有可能从起始机场出发的工件节点的标签
        for label_obj in label_list:
            if self.dominance(label_obj):
                min_pq_label.put(label_obj)
        # 主循环，标签拓展
        index = 1
        while not min_pq_label.empty():
            cur_label = min_pq_label.get()          # 取出当前队列中最优（成本最低）的标签

            # 标签可能在入队后被随后发现的更优标签支配；跳过这类已失效标签，
            # 避免无意义扩展，但不改变最终保留标签集合。
            if cur_label not in self.label_dict.get(cur_label.id, []):
                continue

            index += 1
            '''遍历当前标签的后继节点 succ_node_id，对每个后继节点调用 __gen_new_label() 方法生成扩展标签'''
            for succ_node_id in cur_label.next_jobs:
                succ_node = self.problem.job_dict[succ_node_id]
                new_label = self.__gen_new_label(cur_label, succ_node)
                if new_label is None:
                    continue
                if self.dominance(new_label):
                    min_pq_label.put(new_label)

        # 最终候选只取安全占优后的标签。
        candidate_labels = [
            label
            for labels_at_node in self.label_dict.values()
            for label in labels_at_node
        ]
        if not candidate_labels:
            return []
        self.candidates_examined = len(candidate_labels)

        if self.init_solve:
            # 初始列选择真实成本最低的路径，避免依赖 PriorityQueue 中同优先级对象的偶然顺序。
            best_label = min(candidate_labels, key=lambda label: (label.cost, label.end_time))
            return [self.gen_resource_schedule(best_label, self.s_id)]

        # 严格执行列生成准入规则：只允许检验数不大于 0 的列进入列池。
        negative_labels = [
            label for label in candidate_labels
            if label.cost + self.constraint_dual_value < -Config.reduced_cost_tolerance
        ]
        nonpositive_labels = [
            label for label in candidate_labels
            if label.cost + self.constraint_dual_value <= Config.reduced_cost_tolerance
        ]
        self.negative_reduced_cost_count = len(negative_labels)
        self.nonpositive_reduced_cost_count = len(nonpositive_labels)

        # 生成方案，记录方案索引、检验数、方案
        schedule_list = []
        v_id = self.s_id
        for cur_label in nonpositive_labels:
            schedule = self.gen_resource_schedule(cur_label, v_id)
            schedule.reduced_cost = cur_label.cost + self.constraint_dual_value
            schedule_list.append(schedule)
            v_id += 1
        return schedule_list

    # 批量求解子问题
    def batch_solve(self):
        self.init_solve = True
        schedule_list = []
        for machine in self.problem.machine_list:
            self.machine_id = machine.id
            self.label_dict = {}
            self.target_label = PriorityQueue()
            schedule = self.solve()
            if not schedule:
                continue                                    # 如果没找到任何方案，跳过当前机器
            for job in schedule[0].schedule_list:
                job.assigned_machine = True
            schedule_list += schedule
        for job_id, job in self.problem.job_dict.items():
            job.reset()
        return schedule_list


if __name__ == "__main__":
    # pass
    problem = Problem()
    problem.load_data()
    subproblem = SubProblem(problem)
    # subproblem._SubProblem__get_source_label()



