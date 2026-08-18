import os

class Config(object):
    cancel_cost = 1e5
    reduced_cost_tolerance = 1e-9
    cg_objective_epsilon = 1e-6
    cg_stall_limit = 5
    write_rmp_debug_model = False

    root_folder_path = os.path.dirname(os.path.abspath(__file__))
    data_file_path = os.environ.get(
        "APS_INSTANCE_PATH",
        os.path.join(root_folder_path, 'instances', 'instance_05j_02m.json')
    )

    @classmethod
    def set_data_file_path(cls, path):
        cls.data_file_path = os.path.abspath(path)

