

class Job(object):
    def __init__(self, row):
        self.id = row["job_ID"]
        self.due_time = row["Due Time"]  # 交付时间
        self.processing_times = row.get("Processing Time", {})
        self.pi = 0

        self.assigned_machine = False

    def reset(self):
        self.assigned_machine = False
        self.pi = 0

    def get_processing_time(self, machine_id):
        """获取在指定机器上的加工时间"""
        return self.processing_times.get(machine_id, float('inf'))