import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db



test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def fresh_db():
    """Create empty tables before each test, drop them after."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_user():
    return {"name": "Alice", "email": "alice@example.com", "age": 30}


def create(client, user):
    resp = client.post("/users", json=user)
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------- root ----------

def test_root(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"message": "FastAPI is running"}


# ---------- create ----------

def test_create_user(client, sample_user):
    data = create(client, sample_user)
    assert data["id"] == 1
    assert data["name"] == "Alice"
    assert data["email"] == "alice@example.com"
    assert data["age"] == 30


def test_create_user_duplicate_email(client, sample_user):
    create(client, sample_user)
    resp = client.post("/users", json=sample_user)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Email already exists"


def test_create_user_invalid_email(client, sample_user):
    sample_user["email"] = "not-an-email"
    resp = client.post("/users", json=sample_user)
    assert resp.status_code == 422


def test_create_user_missing_field(client):
    resp = client.post("/users", json={"name": "Bob"})
    assert resp.status_code == 422


# ---------- read ----------

def test_get_users_empty(client):
    resp = client.get("/users")
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_users(client, sample_user):
    create(client, sample_user)
    create(client, {"name": "Bob", "email": "bob@example.com", "age": 25})

    resp = client.get("/users")
    assert resp.status_code == 200
    assert [u["name"] for u in resp.json()] == ["Alice", "Bob"]


def test_get_user(client, sample_user):
    created = create(client, sample_user)
    resp = client.get(f"/users/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == created


def test_get_user_not_found(client):
    resp = client.get("/users/999")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "User not found"


# ---------- update ----------

def test_update_user(client, sample_user):
    created = create(client, sample_user)
    updated = {"name": "Alice Smith", "email": "alice.smith@example.com", "age": 31}

    resp = client.put(f"/users/{created['id']}", json=updated)
    assert resp.status_code == 200
    assert resp.json() == {"id": created["id"], **updated}

    # change persisted
    assert client.get(f"/users/{created['id']}").json()["name"] == "Alice Smith"


def test_update_user_not_found(client, sample_user):
    resp = client.put("/users/999", json=sample_user)
    assert resp.status_code == 404


# ---------- delete ----------

def test_delete_user(client, sample_user):
    created = create(client, sample_user)

    resp = client.delete(f"/users/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == {"message": "User deleted"}

    assert client.get(f"/users/{created['id']}").status_code == 404


def test_delete_user_not_found(client):
    resp = client.delete("/users/999")
    assert resp.status_code == 404