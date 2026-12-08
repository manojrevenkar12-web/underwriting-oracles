from __future__ import annotations

from pathlib import Path

import pytest

from uo import config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg() -> config.Config:
    return config.load(ROOT)


@pytest.fixture(scope="session")
def world(cfg):
    return cfg.split_world("dev")


@pytest.fixture(scope="session")
def reader_quality():
    from uo.validation.documents import evaluate_reader

    return evaluate_reader(5, per_kind=200)
