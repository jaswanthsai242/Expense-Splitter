from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_register_login_and_profile_flow(client: TestClient) -> None:
    # Register user (email should be normalized to lowercase)
    register_resp = client.post(
        "/api/auth/register",
        json={
            "name": "Jaswanth Sai",
            "email": "Jaswanth@IITR.AC.IN",
            "password": "strongpassword",
            "upi_id": "jaswanth@okaxis",
        },
    )
    assert register_resp.status_code == 201
    user_data = register_resp.json()
    assert user_data["email"] == "jaswanth@iitr.ac.in"
    assert user_data["upi_id"] == "jaswanth@okaxis"
    assert "password_hash" not in user_data

    # Duplicate email rejected
    dup_resp = client.post(
        "/api/auth/register",
        json={
            "name": "Duplicate",
            "email": "jaswanth@iitr.ac.in",
            "password": "strongpassword",
        },
    )
    assert dup_resp.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "jaswanth@iitr.ac.in", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login returns JWT
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "jaswanth@iitr.ac.in", "password": "strongpassword"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Unauthenticated /me fails with 401
    assert client.get("/api/auth/me").status_code == 401

    # Authenticated /me returns profile
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["name"] == "Jaswanth Sai"

    # PATCH /me updates name and upi_id
    patch_resp = client.patch(
        "/api/auth/me",
        headers=headers,
        json={"name": "Jaswanth S.", "upi_id": "jaswanth@upi"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Jaswanth S."
    assert patch_resp.json()["upi_id"] == "jaswanth@upi"


def test_group_creation_invites_and_idor_protection(client: TestClient, auth_factory) -> None:
    alice = auth_factory("Alice", "alice@iitr.ac.in", upi_id="alice@upi")
    bob = auth_factory("Bob", "bob@iitr.ac.in")
    charlie = auth_factory("Charlie", "charlie@iitr.ac.in")
    eve = auth_factory("Eve", "eve@iitr.ac.in")

    # Alice creates a group and is auto-enrolled as a member
    create_resp = client.post(
        "/api/groups",
        headers=alice["headers"],
        json={"name": "Rajendra Bhawan Room 204", "description": "Canteen & Chai"},
    )
    assert create_resp.status_code == 201
    group_data = create_resp.json()
    group_id = group_data["id"]
    assert len(group_data["members"]) == 1
    assert group_data["members"][0]["user_id"] == alice["user"]["id"]
    assert group_data["pending_invites"] == []

    # Direct member addition endpoint is disallowed
    assert (
        client.post(
            f"/api/groups/{group_id}/members",
            headers=alice["headers"],
            json={"email": "bob@iitr.ac.in"},
        ).status_code
        in (404, 405)
    )

    # Alice invites Bob (with personal note) -> Bob is NOT a member yet!
    invite_bob = client.post(
        f"/api/groups/{group_id}/invites",
        headers=alice["headers"],
        json={"email": "BOB@iitr.ac.in", "message": "Join our hostel mess ledger!"},
    )
    assert invite_bob.status_code == 201
    bob_invite_id = invite_bob.json()["id"]
    assert invite_bob.json()["status"] == "pending"
    assert invite_bob.json()["invitee_email"] == "bob@iitr.ac.in"

    # Before accepting, Bob cannot access the group (IDOR 403) and sees no joined groups
    assert client.get("/api/groups", headers=bob["headers"]).json() == []
    assert client.get(f"/api/groups/{group_id}", headers=bob["headers"]).status_code == 403

    # Duplicate pending invite returns 409
    assert (
        client.post(
            f"/api/groups/{group_id}/invites",
            headers=alice["headers"],
            json={"email": "bob@iitr.ac.in"},
        ).status_code
        == 409
    )

    # Nonexistent email returns 404
    assert (
        client.post(
            f"/api/groups/{group_id}/invites",
            headers=alice["headers"],
            json={"email": "nobody@iitr.ac.in"},
        ).status_code
        == 404
    )

    # IDOR check: Eve (non-member) cannot view/send/cancel group invites or accept Bob's invite
    assert client.get(f"/api/groups/{group_id}", headers=eve["headers"]).status_code == 403
    assert client.get(f"/api/groups/{group_id}/invites", headers=eve["headers"]).status_code == 403
    assert (
        client.post(
            f"/api/groups/{group_id}/invites",
            headers=eve["headers"],
            json={"email": "eve@iitr.ac.in"},
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/invites/{bob_invite_id}/accept", headers=eve["headers"]).status_code
        == 403
    )

    # Bob checks incoming invites inbox and sees safe pre-join context (no financial leak)
    bob_inbox = client.get("/api/invites", headers=bob["headers"])
    assert bob_inbox.status_code == 200
    assert len(bob_inbox.json()) == 1
    invite_card = bob_inbox.json()[0]
    assert invite_card["group_name"] == "Rajendra Bhawan Room 204"
    assert invite_card["group_description"] == "Canteen & Chai"
    assert invite_card["inviter_name"] == "Alice"
    assert invite_card["member_count"] == 1
    assert "expense_count" not in invite_card
    assert "total_spend_paise" not in invite_card
    assert "member_names_preview" not in invite_card
    assert invite_card["message"] == "Join our hostel mess ledger!"

    # Bob accepts invite and joins the group
    accept_resp = client.post(f"/api/invites/{bob_invite_id}/accept", headers=bob["headers"])
    assert accept_resp.status_code == 200
    assert len(accept_resp.json()["members"]) == 2
    assert accept_resp.json()["pending_invites"] == []
    assert client.get("/api/invites", headers=bob["headers"]).json() == []

    # Bob now sees the group in GET /api/groups
    bob_groups = client.get("/api/groups", headers=bob["headers"])
    assert bob_groups.status_code == 200
    assert len(bob_groups.json()) == 1
    assert bob_groups.json()[0]["member_count"] == 2

    # Inviting already-active Bob returns 409
    assert (
        client.post(
            f"/api/groups/{group_id}/invites",
            headers=alice["headers"],
            json={"email": "bob@iitr.ac.in"},
        ).status_code
        == 409
    )

    # Invite Charlie -> Charlie declines -> Alice re-invites Charlie -> Alice cancels invite
    inv_c1 = client.post(
        f"/api/groups/{group_id}/invites",
        headers=alice["headers"],
        json={"email": "charlie@iitr.ac.in"},
    )
    assert inv_c1.status_code == 201
    c1_id = inv_c1.json()["id"]
    assert client.post(f"/api/invites/{c1_id}/decline", headers=charlie["headers"]).status_code == 200
    assert client.get("/api/invites", headers=charlie["headers"]).json() == []

    inv_c2 = client.post(
        f"/api/groups/{group_id}/invites",
        headers=alice["headers"],
        json={"email": "charlie@iitr.ac.in"},
    )
    assert inv_c2.status_code == 201
    c2_id = inv_c2.json()["id"]
    # Regular member Bob cannot cancel invites (403); owner Alice can (204)
    assert (
        client.delete(
            f"/api/groups/{group_id}/invites/{c2_id}",
            headers=bob["headers"],
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/groups/{group_id}/invites/{c2_id}",
            headers=alice["headers"],
        ).status_code
        == 204
    )
    assert client.get("/api/invites", headers=charlie["headers"]).json() == []
