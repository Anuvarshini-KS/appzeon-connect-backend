import os

os.environ["MONGODB_URI"] = "mongodb://127.0.0.1:27017"
os.environ["MONGODB_DB"] = "appzeon_test"
os.environ["SECRET_KEY"] = "test-secret-key-with-32-bytes-min"
os.environ["SEED"] = "0"

import pytest
from fastapi.testclient import TestClient

from app.database import client as mongo_client
from app.main import app


@pytest.fixture()
def client():
    mongo_client.drop_database("appzeon_test")
    with TestClient(app) as test_client:
        yield test_client
    mongo_client.drop_database("appzeon_test")
