import jwt

from app.security import create_access_token


def bearer(user):
    return {"Authorization": f"Bearer {create_access_token(user)}"}


def test_registration_creates_broadcaster_and_login_returns_jwt(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "person@example.com",
            "display_name": "Person One",
            "password": "a-strong-test-password",
            "role": "admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "broadcaster"
    assert response.json()["access_token"]

    login = client.post("/auth/login", json={"email": "PERSON@example.com", "password": "a-strong-test-password"})
    assert login.status_code == 200
    assert login.json()["user"]["display_name"] == "Person One"


def test_broadcast_and_listen_tokens_are_room_scoped_and_roles_enforced(client, identity_factory, monkeypatch):
    from app.api import broadcast

    monkeypatch.setattr(broadcast, "delete_room", _async_noop)
    admin = identity_factory("admin@example.com", "admin", "Admin One")
    intruder = identity_factory("other-admin@example.com", "admin", "Admin Two")
    register = client.post(
        "/auth/register",
        json={"email": "broadcaster@example.com", "display_name": "Broadcaster", "password": "broadcast-pass-123"},
    )
    broadcaster_id = register.json()["user"]["id"]
    assert register.status_code == 201

    assignment = client.post(
        "/users/assign",
        headers=bearer(admin),
        json={"broadcaster_id": broadcaster_id},
    )
    assert assignment.status_code == 201
    assert client.get("/users", headers=bearer(intruder)).status_code == 200
    assert client.get("/users", headers=bearer(intruder)).json() == []

    broadcaster = client.post(
        "/auth/login",
        json={"email": "broadcaster@example.com", "password": "broadcast-pass-123"},
    )
    start = client.post("/broadcast/start", headers={"Authorization": f"Bearer {broadcaster.json()['access_token']}"})
    assert start.status_code == 200
    start_body = start.json()
    broadcaster_claims = jwt.decode(start_body["token"], options={"verify_signature": False})
    assert broadcaster_claims["video"]["room"] == start_body["room_name"]
    assert broadcaster_claims["video"]["canPublish"] is True
    assert broadcaster_claims["video"]["canSubscribe"] is False
    assert start_body["authorized_listener_identities"] == [admin.id]

    online = client.get("/users/online", headers=bearer(admin))
    assert online.status_code == 200
    assert online.json()[0]["status"] == "broadcasting"

    listen = client.post(f"/listen/{broadcaster_id}", headers=bearer(intruder))
    assert listen.status_code == 403
    listen = client.post(f"/listen/{broadcaster_id}", headers=bearer(admin))
    assert listen.status_code == 200
    listener_claims = jwt.decode(listen.json()["token"], options={"verify_signature": False})
    assert listener_claims["video"]["room"] == start_body["room_name"]
    assert listener_claims["video"]["canPublish"] is False
    assert listener_claims["video"]["canPublishData"] is False
    assert listener_claims["video"]["canSubscribe"] is True

    assert client.post("/listen/stop", headers=bearer(admin)).status_code == 204
    assert client.post("/broadcast/stop", headers={"Authorization": f"Bearer {broadcaster.json()['access_token']}"}).status_code == 204
    history = client.get("/sessions", headers=bearer(admin))
    assert history.status_code == 200
    assert len(history.json()["broadcasts"]) == 1
    assert len(history.json()["listening"]) == 1


def test_broadcaster_cannot_call_admin_endpoints(client, identity_factory):
    broadcaster = identity_factory("b@example.com", "broadcaster")
    response = client.get("/users", headers=bearer(broadcaster))
    assert response.status_code == 403


async def _async_noop(_room_name: str) -> None:
    return None
