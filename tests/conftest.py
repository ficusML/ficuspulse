import os
import tempfile

import pytest

temp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + temp.name + "/suite.db",
    FICUSPULSE_DEMO="0",
    FICUSPULSE_SETUP_KEY="only-a-test",
)
from packages.core.db import Base, engine


@pytest.fixture(autouse=True)
def reset():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from apps.api.main import app

    with TestClient(app, headers={"X-FicusPulse": "1"}) as c:
        r = c.post(
            "/api/v1/session", json={"setup_key": "only-a-test", "password": "testing-only-1234"}
        )
        assert r.status_code == 200, r.text
        yield c
