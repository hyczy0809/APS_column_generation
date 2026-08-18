

class Label(object):
    def __init__(self, id):
        self.id = id                # 标签对应的节点 id
        self.pre_label = None       # 前一个标签的 id
        self.cost = 0               # 当前标签的成本
        self.next_jobs = []         # 后续工件列表
        self.start_time = 0         # 当前标签对应的工件的开始加工时间
        self.end_time = 0           # 当前标签对应的工件的完成加工时间
        self.cur_job = None         # 当前标签对应的工件对象
        self.cur_job_num = 0        # 当前标签对应的工件编号
        # 0: pricing problem 1: init problem
        self.index = 0              # 索引，0表示定价问题，1表示初始化问题
        self.delay = 0              # 当前标签的延误
        self.visited_jobs = frozenset([id])  # elementary 路径已访问工件集合


    def __lt__(self, other):
        if self.index == 0:
            return (self.cost, self.end_time, len(self.visited_jobs)) < (
                other.cost, other.end_time, len(other.visited_jobs)
            )
        else:
            return self.index > other.index

    def equivalent(self, other, tolerance=1e-9):
        return (
            self.id == other.id
            and self.visited_jobs == other.visited_jobs
            and abs(self.cost - other.cost) <= tolerance
            and abs(self.end_time - other.end_time) <= tolerance
        )

    def dominate(self, other, tolerance=1e-9):
        """Elementary 路径的安全占优：同终点、成本/时间不劣、访问集为子集。"""
        if self.id != other.id:
            return False
        no_worse = (
            self.cost <= other.cost + tolerance
            and self.end_time <= other.end_time + tolerance
            and self.visited_jobs.issubset(other.visited_jobs)
        )
        strictly_better = (
            self.cost < other.cost - tolerance
            or self.end_time < other.end_time - tolerance
            or self.visited_jobs != other.visited_jobs
        )
        return no_worse and strictly_better
