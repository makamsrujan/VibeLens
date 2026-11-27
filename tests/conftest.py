import pytest
from vibelens.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "test.sqlite3")
