import json
from config import Config
from machine import Machine
from job import Job

'''
针对每台机器构建无向网络完全图
改为
针对所有工件构建网络图
然后标签拓展的时候直接从那个开始
'''
class Problem():
    def __init__(self):
        self.job_id_list = []                       # 工件列表
        self.job_dict = {}                          # key：job_id，value：job 对象
        self.job_pair_dict = {}
        self.machine_id_list = []
        self.machine_list = []                      # 全部机器对象列表
        self.machine_dict = {}                      # 全部机器对象字典
        self.start_time = 0
        self.cancel_cost = Config.cancel_cost
        self.data_file_path = None

    def load_data(self, data_file_path=None):
        """加载并初始化数据"""
        self.data_file_path = data_file_path or Config.data_file_path
        with open(self.data_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        self.start_time = data["Start Time"]
        self.cancel_cost = float(data.get("Cancel Cost", Config.cancel_cost))
        # 初始化机器
        machines = Machine.initialize_machines(data["Machines"], data["Jobs"])
        self.machine_list = machines
        self.machine_dict = {m.id: m for m in self.machine_list}
        self.machine_id_list = [m.id for m in self.machine_list]

        # print(f'machine_list:{self.machine_list}')
        # print(f'machine_dict:{self.machine_dict}')
        # print(f'machine_id_list list:{self.machine_id_list}')

        # 构建工件数据结构
        for job_data in data["Jobs"]:
            job_id = job_data["Job ID"]
            self.job_id_list.append(job_id)

        # 创建Job对象（包含所有机器的加工时间）
            processing_times = {}
            for op in job_data["Operations"]:
                processing_times.update(op["Processing Time"])

            self.job_dict[job_id] = Job({
                "job_ID": job_id,
                "Due Time": job_data["Due Time"] if job_data["Due Time"] else None,
                "Processing Time": processing_times
            })
            # print(f'job id list:{self.job_id_list}')
            # print(f'job dict:{self.job_dict}')
        self.job_pair_dict = {job_id: [] for job_id in self.job_id_list}

    def build_connections(self):
        """为每台机器构建工件连接关系（完全图）"""
        # 构建完全图连接
        for i in range(len(self.job_id_list)):
            for j in range(i + 1, len(self.job_id_list)):
                job_a, job_b = self.job_id_list[i], self.job_id_list[j]

                # 双向连接（无向图）
                if job_b not in self.job_pair_dict[job_a]:
                    self.job_pair_dict[job_a].append(job_b)
                if job_a not in self.job_pair_dict[job_b]:
                    self.job_pair_dict[job_b].append(job_a)

    def add_source_connections(self):
        """添加虚拟源节点连接（伪节点，实际存储在job_pair_dict中）"""
        source_key = "SOURCE"
        self.job_pair_dict[source_key] = self.job_id_list.copy()

if __name__ == '__main__':
    problem = Problem()
    problem.load_data()
    # problem.build_connections()
    # 示例：检查第一个工件的处理时间
    if problem.job_id_list:
        job_id = problem.job_id_list[0]
        job = problem.job_dict[job_id]
        print(f"Job {job_id} processing times:")
        for machine_id, time in job.processing_times.items():
            if time != float('inf'):
                print(f"  {machine_id}: {time}")
