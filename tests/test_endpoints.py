import uuid
from fastapi.testclient import TestClient
from app.main import app


def random_string(length=8):
    return "deleteMe_" + str(uuid.uuid4())[:length]


client = TestClient(app)
test_payload = {
    "username": random_string(),
    "email": f"{random_string()}@example.com",
    "password": "TestPassword123!",
}

number_of_items = 0
test_id = 0


def test_docs():
    response = client.get("/docs")
    assert response.status_code == 200


def test_read_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to the API"}


def test_read_items():
    response = client.get("/items/")
    assert response.status_code == 200
    global number_of_items
    number_of_items = len(response.json())


def test_create_item():
    response = client.post("/items/", json=test_payload)
    assert response.status_code == 200

    data = response.json()
    assert data["username"] == test_payload["username"]
    assert data["email"] == test_payload["email"]
    assert data["password"] == test_payload["password"]
    assert "id" in data
    global test_id
    test_id = data["id"]

    response = client.get("/items/")
    assert len(response.json()) == number_of_items + 1


def test_update_item():
    test_payload["email"] = f"{random_string()}@example.com"
    response = client.put(f"/items/{test_id}", json=test_payload)
    assert response.status_code == 200

    response = client.get(f"/items/{test_id}")
    data = response.json()
    assert data["username"] == test_payload["username"]
    assert data["email"] == test_payload["email"]
    assert data["password"] == test_payload["password"]


def test_search():
    keyword = "deleteMe_"
    response = client.get(f"/items/search/{keyword}")
    assert response.status_code == 200

    data = response.json()
    assert len(data) >= 1
    assert all(item["id"] > 0 for item in data)


def test_delete_item():
    response = client.delete(f"/items/{test_id}")
    assert response.status_code == 200

    response = client.get("/items/")
    assert len(response.json()) == number_of_items
