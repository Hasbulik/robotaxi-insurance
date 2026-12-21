import pytest

from robotaxi import config


@pytest.fixture
def cfg():
    return config.load_assumptions()
