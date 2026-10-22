"""Keep tests independent of developer database settings."""

import pytest


@pytest.fixture(autouse=True)
def isolate_database_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
