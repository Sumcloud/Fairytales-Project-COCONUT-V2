import copy
import json

import pytest

from TallTale.brief import load_brief
from TallTale.config import ROOT, load_config
from TallTale.planner.schema import StoryPlan
from TallTale.providers import get_providers
from TallTale.providers.mock_provider import sample_plan_dict


@pytest.fixture
def cfg(tmp_path):
    return load_config(ROOT / "config.yaml", {"provider": "mock", "runs_dir": str(tmp_path / "runs")})


@pytest.fixture
def brief():
    return load_brief(ROOT / "examples" / "brief.yaml")


@pytest.fixture
def plan_dict():
    return copy.deepcopy(sample_plan_dict())


@pytest.fixture
def plan(plan_dict):
    return StoryPlan.model_validate(plan_dict)


@pytest.fixture
def mock():
    return get_providers("mock")
