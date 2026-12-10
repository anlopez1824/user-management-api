"""API tests for the /users resource, grouped by operation."""
import pytest


# ---------- Create ----------
class TestCreateUser:
    def test_create_returns_201_and_user(self, client, user_payload):
        response = client.post("/users", json=user_payload)
        assert response.status_code == 201
        body = response.json()
        assert body["id"] > 0
        assert body["username"] == "jdoe"
        assert body["role"] == "user"
        assert body["active"] is True
        assert body["created_at"] == body["updated_at"]
        assert response.headers["Location"] == f"/users/{body['id']}"

    def test_defaults_role_and_active(self, client, user_payload):
        del user_payload["role"], user_payload["active"]
        body = client.post("/users", json=user_payload).json()
        assert body["role"] == "user"
        assert body["active"] is True

    def test_username_is_lowercased_and_names_trimmed(self, client, user_payload):
        user_payload.update(username="JDoe", first_name="  John ")
        body = client.post("/users", json=user_payload).json()
        assert body["username"] == "jdoe"
        assert body["first_name"] == "John"

    def test_duplicate_username_returns_409(self, client, user_payload, created_user):
        user_payload["email"] = "other@example.com"
        response = client.post("/users", json=user_payload)
        assert response.status_code == 409
        assert "username" in response.json()["detail"]

    def test_duplicate_email_is_case_insensitive(self, client, user_payload, created_user):
        user_payload.update(username="another", email="JDOE@example.com")
        response = client.post("/users", json=user_payload)
        assert response.status_code == 409
        assert "email" in response.json()["detail"]

    @pytest.mark.parametrize(
        "field,value",
        [
            ("email", "not-an-email"),
            ("username", "ab"),
            ("username", "has spaces"),
            ("username", "x" * 51),
            ("role", "superuser"),
            ("first_name", "   "),
            ("last_name", ""),
            ("active", "maybe"),
        ],
    )
    def test_invalid_fields_return_422(self, client, user_payload, field, value):
        user_payload[field] = value
        response = client.post("/users", json=user_payload)
        assert response.status_code == 422

    @pytest.mark.parametrize("missing", ["username", "email", "first_name", "last_name"])
    def test_missing_required_field_returns_422(self, client, user_payload, missing):
        del user_payload[missing]
        assert client.post("/users", json=user_payload).status_code == 422

    def test_unknown_fields_are_rejected(self, client, user_payload):
        user_payload["id"] = 999
        assert client.post("/users", json=user_payload).status_code == 422


# ---------- Read ----------
class TestReadUsers:
    def test_get_by_id(self, client, created_user):
        response = client.get(f"/users/{created_user['id']}")
        assert response.status_code == 200
        assert response.json() == created_user

    def test_get_missing_returns_404(self, client):
        response = client.get("/users/9999")
        assert response.status_code == 404
        assert response.json() == {"detail": "User 9999 not found"}

    def test_get_with_non_integer_id_returns_422(self, client):
        assert client.get("/users/abc").status_code == 422

    def test_list_empty(self, client):
        assert client.get("/users").json() == {"total": 0, "skip": 0, "limit": 50, "items": []}

    def _seed(self, client, user_payload, n=5):
        for i in range(n):
            client.post(
                "/users",
                json={**user_payload, "username": f"user{i}", "email": f"user{i}@example.com",
                      "role": "admin" if i % 2 == 0 else "guest", "active": i < 3},
            )

    def test_list_pagination(self, client, user_payload):
        self._seed(client, user_payload)
        body = client.get("/users", params={"skip": 2, "limit": 2}).json()
        assert body["total"] == 5
        assert [u["username"] for u in body["items"]] == ["user2", "user3"]

    def test_list_filters(self, client, user_payload):
        self._seed(client, user_payload)
        admins = client.get("/users", params={"role": "admin"}).json()
        assert admins["total"] == 3
        active_guests = client.get("/users", params={"role": "guest", "active": True}).json()
        assert [u["username"] for u in active_guests["items"]] == ["user1"]

    @pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}, {"role": "x"}])
    def test_list_invalid_query_returns_422(self, client, params):
        assert client.get("/users", params=params).status_code == 422


# ---------- Update ----------
class TestUpdateUser:
    def test_put_replaces_user(self, client, created_user, user_payload):
        new = {**user_payload, "first_name": "Johnny", "role": "admin", "active": False}
        response = client.put(f"/users/{created_user['id']}", json=new)
        assert response.status_code == 200
        body = response.json()
        assert body["first_name"] == "Johnny"
        assert body["role"] == "admin"
        assert body["active"] is False
        assert body["created_at"] == created_user["created_at"]
        assert body["updated_at"] >= created_user["updated_at"]

    def test_put_requires_all_fields(self, client, created_user):
        response = client.put(f"/users/{created_user['id']}", json={"first_name": "X"})
        assert response.status_code == 422

    def test_patch_changes_only_sent_fields(self, client, created_user):
        response = client.patch(f"/users/{created_user['id']}", json={"active": False})
        assert response.status_code == 200
        body = response.json()
        assert body["active"] is False
        assert body["email"] == created_user["email"]

    def test_patch_empty_body_is_noop(self, client, created_user):
        response = client.patch(f"/users/{created_user['id']}", json={})
        assert response.status_code == 200
        assert response.json()["updated_at"] == created_user["updated_at"]

    def test_patch_same_username_is_allowed(self, client, created_user):
        response = client.patch(f"/users/{created_user['id']}", json={"username": "jdoe"})
        assert response.status_code == 200

    def test_update_to_taken_email_returns_409(self, client, created_user, user_payload):
        other = client.post("/users", json={**user_payload, "username": "other", "email": "o@example.com"}).json()
        response = client.patch(f"/users/{other['id']}", json={"email": created_user["email"]})
        assert response.status_code == 409

    def test_update_missing_user_returns_404(self, client, user_payload):
        assert client.put("/users/9999", json=user_payload).status_code == 404
        assert client.patch("/users/9999", json={"active": False}).status_code == 404

    def test_patch_invalid_value_returns_422(self, client, created_user):
        assert client.patch(f"/users/{created_user['id']}", json={"role": "root"}).status_code == 422


# ---------- Delete ----------
class TestDeleteUser:
    def test_delete_then_get_returns_404(self, client, created_user):
        response = client.delete(f"/users/{created_user['id']}")
        assert response.status_code == 204
        assert response.content == b""
        assert client.get(f"/users/{created_user['id']}").status_code == 404

    def test_delete_missing_returns_404(self, client):
        assert client.delete("/users/9999").status_code == 404


# ---------- Misc ----------
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_request_id_header_is_returned(client):
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_openapi_documents_all_operations(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths["/users"]) == {"get", "post"}
    assert set(paths["/users/{user_id}"]) == {"get", "put", "patch", "delete"}
