from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app as fastapi_app
from app.models.group import Group, GroupInvite, GroupJoinRequest, GroupMember
from app.schemas.expense import MAX_AMOUNT_PAISE


def test_departed_member_expenses_are_locked_and_preserve_zero_sum(
    client: TestClient,
    auth_factory,
) -> None:
    alice = auth_factory("Alice Lock", "alice_lock@iitr.ac.in")
    bob = auth_factory("Bob Lock", "bob_lock@iitr.ac.in")
    alice_id = alice["user"]["id"]
    bob_id = bob["user"]["id"]

    group_id = client.post(
        "/api/groups",
        headers=alice["headers"],
        json={"name": "Locked Ledger Group"},
    ).json()["id"]

    inv = client.post(
        f"/api/groups/{group_id}/invites",
        headers=alice["headers"],
        json={"email": "bob_lock@iitr.ac.in"},
    ).json()["id"]
    assert client.post(f"/api/invites/{inv}/accept", headers=bob["headers"]).status_code == 200

    # Alice pays 10000 split equally; Bob pays 2000 split equally
    e1 = client.post(
        f"/api/groups/{group_id}/expenses",
        headers=alice["headers"],
        json={
            "title": "Dinner",
            "amount_paise": 10000,
            "paid_by": alice_id,
            "split_type": "equal",
            "participant_ids": [alice_id, bob_id],
        },
    )
    assert e1.status_code == 201
    assert e1.json()["is_locked"] is False
    e1_id = e1.json()["id"]

    e2 = client.post(
        f"/api/groups/{group_id}/expenses",
        headers=bob["headers"],
        json={
            "title": "Coffee",
            "amount_paise": 2000,
            "paid_by": bob_id,
            "split_type": "equal",
            "participant_ids": [alice_id, bob_id],
        },
    )
    assert e2.status_code == 201
    e2_id = e2.json()["id"]

    # Bob settles net 4000 paise to Alice, then leaves
    settle = client.post(
        f"/api/groups/{group_id}/settlements",
        headers=bob["headers"],
        json={"payer_id": bob_id, "payee_id": alice_id, "amount_paise": 4000},
    )
    assert settle.status_code == 201
    assert client.post(f"/api/groups/{group_id}/leave", headers=bob["headers"]).status_code == 200

    # Both expenses involving departed Bob must be locked and reject PUT/DELETE with 409
    expenses = client.get(f"/api/groups/{group_id}/expenses", headers=alice["headers"]).json()
    assert len(expenses) == 2
    assert all(exp["is_locked"] is True for exp in expenses)
    assert all(exp["lock_reason"] for exp in expenses)

    for exp_id in (e1_id, e2_id):
        put_resp = client.put(
            f"/api/groups/{group_id}/expenses/{exp_id}",
            headers=alice["headers"],
            json={
                "title": "Rewrite History",
                "amount_paise": 100,
                "paid_by": alice_id,
                "split_type": "equal",
                "participant_ids": [alice_id],
            },
        )
        assert put_resp.status_code == 409
        del_resp = client.delete(
            f"/api/groups/{group_id}/expenses/{exp_id}",
            headers=alice["headers"],
        )
        assert del_resp.status_code == 409

    # Remaining member balances must stay valid (sum == 0, never 500 DebtSimplificationError)
    bal = client.get(f"/api/groups/{group_id}/balances", headers=alice["headers"])
    assert bal.status_code == 200
    assert bal.json()["balances"][0]["net_balance_paise"] == 0
    assert bal.json()["simplified_transfers"] == []


def test_search_wildcard_bypass_blocked_and_upi_validated(
    client: TestClient,
    auth_factory,
) -> None:
    searcher = auth_factory("Searcher", "searcher@iitr.ac.in")
    auth_factory("Target Student", "target_student@iitr.ac.in")

    for bad_q in ("%%%", "___", "%a_", "a%%"):
        resp = client.get(f"/api/users/search?q={bad_q}", headers=searcher["headers"])
        assert resp.status_code == 200
        assert resp.json() == []

    good_resp = client.get("/api/users/search?q=tar", headers=searcher["headers"])
    assert good_resp.status_code == 200
    assert [u["email"] for u in good_resp.json()] == ["target_student@iitr.ac.in"]

    # Invalid UPI rejected on register and PATCH /me
    bad_reg = client.post(
        "/api/auth/register",
        json={
            "name": "Bad Upi",
            "email": "bad_upi@iitr.ac.in",
            "password": "password123",
            "upi_id": "invalid upi string",
        },
    )
    assert bad_reg.status_code == 422

    bad_patch = client.patch(
        "/api/auth/me",
        headers=searcher["headers"],
        json={"upi_id": "notvalid"},
    )
    assert bad_patch.status_code == 422

    ok_patch = client.patch(
        "/api/auth/me",
        headers=searcher["headers"],
        json={"upi_id": "searcher@okaxis"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["upi_id"] == "searcher@okaxis"

    cleared_patch = client.patch(
        "/api/auth/me",
        headers=searcher["headers"],
        json={"upi_id": None},
    )
    assert cleared_patch.status_code == 200
    assert cleared_patch.json()["upi_id"] is None


def test_bigint_overflow_amounts_return_422(client: TestClient, auth_factory) -> None:
    alice = auth_factory("Alice Cap", "alice_cap@iitr.ac.in")
    bob = auth_factory("Bob Cap", "bob_cap@iitr.ac.in")
    alice_id = alice["user"]["id"]
    bob_id = bob["user"]["id"]

    group_id = client.post(
        "/api/groups",
        headers=alice["headers"],
        json={"name": "Overflow Test"},
    ).json()["id"]
    inv = client.post(
        f"/api/groups/{group_id}/invites",
        headers=alice["headers"],
        json={"email": "bob_cap@iitr.ac.in"},
    ).json()["id"]
    client.post(f"/api/invites/{inv}/accept", headers=bob["headers"])

    too_big = MAX_AMOUNT_PAISE + 1
    huge_64bit_overflow = 10**20

    for amount in (too_big, huge_64bit_overflow):
        exp_resp = client.post(
            f"/api/groups/{group_id}/expenses",
            headers=alice["headers"],
            json={
                "title": "Too Huge",
                "amount_paise": amount,
                "paid_by": alice_id,
                "split_type": "equal",
                "participant_ids": [alice_id, bob_id],
            },
        )
        assert exp_resp.status_code == 422

        settle_resp = client.post(
            f"/api/groups/{group_id}/settlements",
            headers=alice["headers"],
            json={"payer_id": alice_id, "payee_id": bob_id, "amount_paise": amount},
        )
        assert settle_resp.status_code == 422


def test_partial_unique_indexes_enforced_at_db_level(
    client: TestClient,
    auth_factory,
    db_session: Session,
) -> None:
    owner = auth_factory("OwnerIdx", "owner_idx@iitr.ac.in")
    u1 = auth_factory("User1Idx", "u1_idx@iitr.ac.in")
    u2 = auth_factory("User2Idx", "u2_idx@iitr.ac.in")

    group_id_str = client.post(
        "/api/groups",
        headers=owner["headers"],
        json={"name": "Index Guard Group"},
    ).json()["id"]

    import uuid

    gid = uuid.UUID(group_id_str)
    owner_uid = uuid.UUID(owner["user"]["id"])
    u1_uid = uuid.UUID(u1["user"]["id"])
    u2_uid = uuid.UUID(u2["user"]["id"])

    # Cannot have two co_admins in the same group
    db_session.add(GroupMember(group_id=gid, user_id=u1_uid, role="co_admin"))
    db_session.commit()

    db_session.add(GroupMember(group_id=gid, user_id=u2_uid, role="co_admin"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Cannot have two pending invites for same (group_id, invitee_id)
    db_session.add(GroupInvite(group_id=gid, invited_by=owner_uid, invitee_id=u2_uid, status="pending"))
    db_session.commit()
    db_session.add(GroupInvite(group_id=gid, invited_by=owner_uid, invitee_id=u2_uid, status="pending"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Cannot have two pending join requests for same (group_id, requester_id)
    db_session.add(GroupJoinRequest(group_id=gid, requester_id=u2_uid, status="pending"))
    db_session.commit()
    db_session.add(GroupJoinRequest(group_id=gid, requester_id=u2_uid, status="pending"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
