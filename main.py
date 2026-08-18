"""列生成统一入口：可无参运行（config 默认算例），也可指定 JSON 算例路径。"""

import argparse
import contextlib
import io
import json
import time
from pathlib import Path

from problem import Problem
from CG import ColumnGeneration


def run(instance_path: str | None = None):
    """运行列生成并返回统一指标 dict；instance_path 为空时使用 config 默认算例。"""
    if instance_path is None:
        from config import Config
        instance_path = Config.data_file_path

    problem = Problem()
    problem.load_data(instance_path)
    problem.build_connections()
    solver = ColumnGeneration(problem)
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        metrics = solver.solve()
    metrics["instance"] = str(Path(instance_path).resolve())
    metrics["algorithm_log"] = captured.getvalue().splitlines()
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", nargs="?", default=None,
                        help="JSON 算例路径；不传则使用 config.py 的默认算例")
    parser.add_argument("--output", default=None, help="将指标 JSON 写入该文件")
    args = parser.parse_args()

    start = time.perf_counter()
    metrics = run(args.instance)
    metrics["wall_time_seconds"] = time.perf_counter() - start

    rendered = json.dumps(metrics, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
