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

def test_nuanced_clone_detection():
    created_ids = []
    try:
        base_handle = f"deleteMe_alice_{uuid.uuid4().hex[:5]}"
        orig_res = client.post(
            "/items/",
            json={
                "username": base_handle,
                "email": f"{base_handle}@gmail.com",
                "password": "UniqueOriginalPass!99",
            },
            headers={"X-Simulated-IP": "198.51.100.10"},
        )
        assert orig_res.status_code == 200
        orig_data = orig_res.json()
        created_ids.append(orig_data["id"])
        assert orig_data["verdict"] == "AUTHENTIC"
        assert orig_data["risk_score"] < 25

        # Same IP, unrelated handle/email/password -> shared Wi-Fi dampened
        wifi_handle = f"deleteMe_bob_{uuid.uuid4().hex[:5]}"
        wifi_res = client.post(
            "/items/",
            json={
                "username": wifi_handle,
                "email": f"{wifi_handle}@yahoo.com",
                "password": "CompletelyDifferent!42",
            },
            headers={"X-Simulated-IP": "198.51.100.10"},
        )
        assert wifi_res.status_code == 200
        wifi_data = wifi_res.json()
        created_ids.append(wifi_data["id"])
        assert wifi_data["verdict"] == "AUTHENTIC"
        assert wifi_data["signals"]["dampened"] is True

        # Homoglyph + Gmail alias + password reuse + same IP -> Sybil clone
        clone_handle = base_handle.replace("alice", "4l1ce") + "_official"
        clone_res = client.post(
            "/items/",
            json={
                "username": clone_handle,
                "email": f"{base_handle}+clone@gmail.com",
                "password": "UniqueOriginalPass!99",
            },
            headers={"X-Simulated-IP": "198.51.100.10"},
        )
        assert clone_res.status_code == 200
        clone_data = clone_res.json()
        created_ids.append(clone_data["id"])
        assert clone_data["verdict"] == "COORDINATED_CLONE"
        assert clone_data["risk_score"] >= 75
        assert clone_data["matched_username"] == base_handle

        # Human-in-the-loop override
        patch_res = client.patch(
            f"/items/{clone_data['id']}/review",
            json={
                "verdict": "AUTHENTIC",
                "review_status": "VERIFIED_REAL",
            },
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["review_status"] == "VERIFIED_REAL"
    finally:
        for item_id in created_ids:
            client.delete(f"/items/{item_id}")