class Machine(object):
    def __init__(self, row):
        self.id = row["Machine ID"]
        self.capable_jobs = set()

    def __str__(self):
        return f"Machine(id={self.id}, operations={self.operations}, capable_jobs={self.capable_jobs})"

    @classmethod
    def initialize_machines(cls, machines_data, jobs_data):
        """
        初始化机器集合，并建立机器-工件的处理能力关系

        参数:
            machines_data: 机器原始数据列表
            jobs_data: 工单原始数据列表

        返回:
            机器对象列表
        """
        # 创建机器对象
        machines = {m["Machine ID"]: cls(m) for m in machines_data}

        # 构建处理能力关系
        for job in jobs_data:
            job_id = job["Job ID"]
            for operation in job["Operations"]:
                for machine_id, processing_time in operation["Processing Time"].items():
                    # 如果处理时间有效且机器存在
                    if (processing_time != float('inf')
                        and machine_id in machines
                        and job_id not in machines[machine_id].capable_jobs
                    ):
                        machines[machine_id].capable_jobs.add(job_id)

        return list(machines.values())

import json
from config import Config

if __name__ == '__main__':
    # 测试Machine类是否能正确读取数据
    print("Testing Machine class...")

    # 从配置文件读取JSON文件路径
    json_file_path = Config.data_file_path

    try:
        # 读取JSON文件
        with open(json_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 获取Machines数据
        machines_data = data["Machines"]

        # 创建Machine对象
        machines = [Machine(row) for row in machines_data]

        # 打印测试
        print(f"\nLoaded {len(machines)} machines:")
        for i, machine in enumerate(machines[:3], 1):
            print(f"{i}. {machine.id}")

    except FileNotFoundError:
        print(f"Error: JSON file not found at {json_file_path}")
    except json.JSONDecodeError:
        print(f"Error: Failed to decode JSON from {json_file_path}")
    except KeyError as e:
        print(f"Error: Missing expected key in JSON data - {str(e)}")
    except Exception as e:
        print(f"An unexpected error occurred: {str(e)}")

    print("Testing Machine class with job capability...")

    try:
        with open(Config.data_file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 使用新的初始化方法
        machines = Machine.initialize_machines(data["Machines"], data["Jobs"])

        # 打印机器及其能处理的工件
        print(f"\nLoaded {len(machines)} machines with capabilities:")
        for machine in machines:
            print(f"{machine.id} can process {len(machine.capable_jobs)} jobs: {sorted(machine.capable_jobs)}")

        # 示例：查找能处理特定工件的机器
        sample_job_id = 6
        print(f"\nMachines capable of processing job {sample_job_id}:")
        capable_machines = [m.id for m in machines if sample_job_id in m.capable_jobs]
        print(capable_machines)

    except Exception as e:
        print(f"Error: {str(e)}")