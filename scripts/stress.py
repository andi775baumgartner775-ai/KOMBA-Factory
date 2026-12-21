"""Reproducible project/assembly load test. Run with uv run --frozen python scripts/stress.py."""

import os
from copy import deepcopy
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter

from cadwb.core.templates import plate
from cadwb.service.project import Project, create_project
from cadwb.service.worker import InProcessEngine


def stress(folder):
    os.environ["CADWB_STATE_DIR"] = str(folder / "state")
    engine = InProcessEngine()
    root = create_project(folder / "plate", "plate")
    project = Project(root, engine)
    times = []
    try:
        for index in range(1000):
            start = perf_counter()
            project.apply([{"op": "set_parameter", "id": "width", "value": 60 + index * 0.05}], project.revision)
            times.append(perf_counter() - start)
        final = project.revision
    finally:
        project.close()
    project = Project(root, engine)
    try:
        assert final == project.revision
        assert project.undo() != final and project.redo() == final
    finally:
        project.close()
    print("1000 changes, seconds: median", median(times), "p95", quantiles(times, n=100)[94], flush=True)

    for count in (20, 50, 100):
        model = plate()
        part = model["parts"].pop()
        for i in range(count):
            copy = deepcopy(part)
            copy["id"] = f"p{i}"
            copy["assembly_pose"] = {"translation": [90 * (i % 10), 60 * (i // 10), 0]}
            model["parts"].append(copy)
        start = perf_counter()
        report = engine.call("report", model_data=model)
        assert not report["blocking"] and not any(report["summary"][s] for s in ["fail", "error"])
        print(count, "parts, report seconds", perf_counter() - start, flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        stress(Path(folder))
