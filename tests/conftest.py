import pytest
from fastapi.testclient import TestClient

from server.app import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# Delhi, 2026-01-14 06:00 UT (the live smoke-test fixture).
DELHI = {"lat": 28.6139, "lon": 77.2090}
JD_FIXTURE = 2461054.75
