import json

import ezdxf
import pytest

from plan_to_dxf import export, load

from .helpers import SAMPLE


@pytest.fixture(scope="session")
def sample_plan():
    return load(SAMPLE)


@pytest.fixture(scope="session")
def sample_data():
    return json.loads(SAMPLE.read_text())


@pytest.fixture(scope="session")
def sample_doc(sample_plan, tmp_path_factory):
    path = tmp_path_factory.mktemp("dxf") / "sample.dxf"
    export(sample_plan, path)
    return ezdxf.readfile(path)
