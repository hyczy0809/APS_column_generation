"""无需 pytest 的最小端到端测试；必须由项目 Python 3.12 虚拟环境运行。"""

import sys
import unittest
from pathlib import Path

from arc_model import solve_arc_model
from main import run as run_column_generation


ROOT = Path(__file__).resolve().parent
SMALL_INSTANCE = ROOT / "instances" / "instance_05j_02m.json"


class EndToEndSmokeTest(unittest.TestCase):
    def test_python_version_and_matching_objective(self):
        self.assertEqual(sys.version_info[:2], (3, 12))
        cg = run_column_generation(str(SMALL_INSTANCE))
        arc = solve_arc_model(str(SMALL_INSTANCE), time_limit=60, output_flag=0)
        self.assertEqual(arc["status"], "OPTIMAL")
        self.assertAlmostEqual(cg["objective"], arc["objective"], places=6)
        self.assertAlmostEqual(arc["objective"], 12.0, places=6)


if __name__ == "__main__":
    unittest.main()

