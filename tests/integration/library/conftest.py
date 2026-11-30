import pytest


@pytest.fixture(autouse=True)
def _database(init_db):
    """Every library journey reads and writes users' marks."""
