class Schedule(object):
    def __init__(self, id):
        self.id = id                    # 方案 id
        self.machine_id = None          # 采取该调度方案的机器 id
        self.end_time = None            # 机器完成加工时间
        self.delay_time = None          # 方案总延误交付时间
        self.schedule_list = []         # 方案中的工件列表
        self.terminating_label = None   # 保存方案的终止Label，实现方案与标签链的关联
        self.reduced_cost = None        # 定价阶段的检验数；初始列为 None

    def print_schedule(self):
        print("------------" + "machine_id：" + str(self.machine_id) + "_schedule_delay_time：" + str(
            self.delay_time) + "-----------------")
        for job in self.schedule_list:
            print("job_id:", job.id, "processing_times:", job.processing_times, "due_time:", job.due_time)
