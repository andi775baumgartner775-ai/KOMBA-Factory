import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CADWB_STATE_DIR", str(tmp_path / "_state"))
    yield


@pytest.fixture
def engine():
    from cadwb.service.worker import InProcessEngine
    return InProcessEngine()


@pytest.fixture
def make_project(tmp_path, engine):
    from cadwb.service.project import Project, create_project
    opened = []

    def _make(template="enclosure", name="Gehäuse Projekt"):
        root = create_project(tmp_path / name, template)
        p = Project(root, engine)
        opened.append(p)
        return p

    yield _make
    for p in opened:
        p.close()
