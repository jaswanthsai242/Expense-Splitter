from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.auth.dependencies import (
    get_current_user,
    require_group_admin,
    require_group_member,
)
from app.database import get_db
from app.models.group import (
    Group,
    GroupActivity,
    GroupInvite,
    GroupJoinRequest,
    GroupMember,
    generate_join_code,
    utcnow,
)
from app.models.user import User
from app.schemas.group import (
    GroupCreateRequest,
    GroupDetailResponse,
    GroupJoinRequestResponse,
    GroupLookupResponse,
    GroupMemberResponse,
    GroupPendingInviteResponse,
    GroupSummaryResponse,
    JoinRequestCreateRequest,
)
from app.services.ledger import (
    get_user_net_balances_by_group,
    lock_group_for_update,
    record_group_activity,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])

_ROLE_SORT_ORDER = {"owner": 0, "co_admin": 1, "member": 2}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_activity_unread(
    activity: GroupActivity,
    viewer_user_id: uuid.UUID,
    seen_at: datetime,
) -> bool:
    if activity.actor_id == viewer_user_id:
        return False
    return _as_utc(activity.created_at) > _as_utc(seen_at)


def _fetch_unread_activity_counts(
    db: Session,
    viewer_user_id: uuid.UUID,
    group_ids: list[uuid.UUID],
) -> dict[uuid.UUID, int]:
    if not group_ids:
        return {}
    rows = db.execute(
        select(GroupActivity.group_id, func.count(GroupActivity.id))
        .join(
            GroupMember,
            (GroupMember.group_id == GroupActivity.group_id)
            & (GroupMember.user_id == viewer_user_id),
        )
        .where(
            GroupActivity.group_id.in_(group_ids),
            or_(GroupActivity.actor_id.is_(None), GroupActivity.actor_id != viewer_user_id),
            GroupActivity.created_at
            > func.coalesce(GroupMember.last_activity_seen_at, GroupMember.joined_at),
        )
        .group_by(GroupActivity.group_id)
    ).all()
    return {gid: int(cnt) for gid, cnt in rows}


def _require_locked_membership(
    db: Session,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_roles: tuple[str, ...] | None = None,
    forbidden_detail: str = "You are not authorized to perform this action",
) -> GroupMember:
    """Lock the group row and re-verify the caller's live membership/role."""
    lock_group_for_update(db, group_id)
    membership = db.scalar(
        select(GroupMember)
        .where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if membership is None or (allowed_roles is not None and membership.role not in allowed_roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=forbidden_detail)
    return membership


def _generate_unique_join_code(db: Session) -> str:
    for _ in range(10):
        candidate = generate_join_code()
        exists = db.scalar(select(Group.id).where(Group.join_code == candidate))
        if exists is None:
            return candidate
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not generate a unique group code",
    )


def fetch_group_members(db: Session, group_id: uuid.UUID) -> list[GroupMemberResponse]:
    rows = db.execute(
        select(GroupMember, User)
        .join(User, GroupMember.user_id == User.id)
        .where(GroupMember.group_id == group_id)
        .order_by(GroupMember.joined_at.asc(), User.name.asc())
    ).all()

    members = [
        GroupMemberResponse(
            user_id=user.id,
            name=user.name,
            email=user.email,
            upi_id=user.upi_id,
            role=membership.role,  # type: ignore[arg-type]
            joined_at=membership.joined_at,
        )
        for membership, user in rows
    ]
    members.sort(key=lambda m: (_ROLE_SORT_ORDER.get(m.role, 9), m.name.lower()))
    return members


def fetch_pending_group_invites(
    db: Session, group_id: uuid.UUID
) -> list[GroupPendingInviteResponse]:
    invitee_user = aliased(User)
    inviter_user = aliased(User)
    rows = db.execute(
        select(GroupInvite, invitee_user, inviter_user)
        .join(invitee_user, GroupInvite.invitee_id == invitee_user.id)
        .join(inviter_user, GroupInvite.invited_by == inviter_user.id)
        .where(
            GroupInvite.group_id == group_id,
            GroupInvite.status == "pending",
        )
        .order_by(GroupInvite.created_at.desc())
    ).all()

    return [
        GroupPendingInviteResponse(
            id=invite.id,
            group_id=invite.group_id,
            invitee_id=invitee.id,
            invitee_name=invitee.name,
            invitee_email=invitee.email,
            invited_by=inviter.id,
            invited_by_name=inviter.name,
            message=invite.message,
            status=invite.status,
            created_at=invite.created_at,
        )
        for invite, invitee, inviter in rows
    ]


def fetch_pending_join_requests(
    db: Session, group_id: uuid.UUID
) -> list[GroupJoinRequestResponse]:
    rows = db.execute(
        select(GroupJoinRequest, User)
        .join(User, GroupJoinRequest.requester_id == User.id)
        .where(
            GroupJoinRequest.group_id == group_id,
            GroupJoinRequest.status == "pending",
        )
        .order_by(GroupJoinRequest.created_at.desc())
    ).all()

    return [
        GroupJoinRequestResponse(
            id=req.id,
            group_id=req.group_id,
            requester_id=requester.id,
            requester_name=requester.name,
            requester_email=requester.email,
            message=req.message,
            status=req.status,
            created_at=req.created_at,
        )
        for req, requester in rows
    ]


def build_group_detail(
    db: Session,
    group: Group,
    viewer_user_id: uuid.UUID,
) -> GroupDetailResponse:
    members = fetch_group_members(db, group.id)
    viewer_membership = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group.id,
            GroupMember.user_id == viewer_user_id,
        )
    )
    my_role = viewer_membership.role if viewer_membership else "member"
    is_admin = my_role in ("owner", "co_admin")
    unread_count = _fetch_unread_activity_counts(db, viewer_user_id, [group.id]).get(group.id, 0)

    return GroupDetailResponse(
        id=group.id,
        name=group.name,
        description=group.description,
        join_code=group.join_code,
        my_role=my_role,  # type: ignore[arg-type]
        created_by=group.created_by,
        created_at=group.created_at,
        unread_activity_count=unread_count,
        members=members,
        pending_invites=fetch_pending_group_invites(db, group.id) if is_admin else [],
        pending_join_requests=fetch_pending_join_requests(db, group.id) if is_admin else [],
    )


@router.get("/lookup", response_model=GroupLookupResponse)
def lookup_group_by_code(
    code: str = Query(min_length=4, max_length=16),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupLookupResponse:
    """Look up minimal safe metadata for a group using its exact permanent join code."""
    normalized_code = code.strip().upper()
    group = db.scalar(select(Group).where(Group.join_code == normalized_code))
    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No group found with that code",
        )

    member_count = int(
        db.scalar(
            select(func.count(GroupMember.user_id)).where(GroupMember.group_id == group.id)
        )
        or 0
    )
    already_member = (
        db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group.id,
                GroupMember.user_id == current_user.id,
            )
        )
        is not None
    )
    has_pending_request = (
        db.scalar(
            select(GroupJoinRequest).where(
                GroupJoinRequest.group_id == group.id,
                GroupJoinRequest.requester_id == current_user.id,
                GroupJoinRequest.status == "pending",
            )
        )
        is not None
    )
    has_pending_invite = (
        db.scalar(
            select(GroupInvite).where(
                GroupInvite.group_id == group.id,
                GroupInvite.invitee_id == current_user.id,
                GroupInvite.status == "pending",
            )
        )
        is not None
    )

    return GroupLookupResponse(
        group_id=group.id,
        name=group.name,
        description=group.description,
        member_count=member_count,
        already_member=already_member,
        has_pending_request=has_pending_request,
        has_pending_invite=has_pending_invite,
    )


@router.post(
    "/join-requests",
    response_model=GroupJoinRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_join_request(
    payload: JoinRequestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupJoinRequestResponse:
    """Send a join request to a group using its permanent code (requires admin approval)."""
    group = db.scalar(select(Group).where(Group.join_code == payload.join_code))
    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No group found with that code",
        )

    lock_group_for_update(db, group.id)

    already_member = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group.id,
            GroupMember.user_id == current_user.id,
        )
    )
    if already_member is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already a member of this group",
        )

    existing_request = db.scalar(
        select(GroupJoinRequest).where(
            GroupJoinRequest.group_id == group.id,
            GroupJoinRequest.requester_id == current_user.id,
            GroupJoinRequest.status == "pending",
        )
    )
    if existing_request is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending join request for this group",
        )

    existing_invite = db.scalar(
        select(GroupInvite).where(
            GroupInvite.group_id == group.id,
            GroupInvite.invitee_id == current_user.id,
            GroupInvite.status == "pending",
        )
    )
    if existing_invite is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending invitation to this group—accept it from your dashboard",
        )

    join_req = GroupJoinRequest(
        group_id=group.id,
        requester_id=current_user.id,
        status="pending",
        message=payload.message,
    )
    db.add(join_req)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending join request for this group",
        ) from exc
    db.refresh(join_req)

    return GroupJoinRequestResponse(
        id=join_req.id,
        group_id=join_req.group_id,
        requester_id=current_user.id,
        requester_name=current_user.name,
        requester_email=current_user.email,
        message=join_req.message,
        status=join_req.status,
        created_at=join_req.created_at,
    )


@router.post("", response_model=GroupDetailResponse, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailResponse:
    """Create a new group with a permanent join code and enroll the creator as owner."""
    group: Group | None = None
    for _ in range(10):
        candidate_group = Group(
            name=payload.name,
            description=payload.description,
            join_code=_generate_unique_join_code(db),
            created_by=current_user.id,
        )
        db.add(candidate_group)
        try:
            db.flush()
            now = utcnow()
            db.add(
                GroupMember(
                    group_id=candidate_group.id,
                    user_id=current_user.id,
                    role="owner",
                    last_activity_seen_at=now,
                )
            )
            record_group_activity(
                db,
                group_id=candidate_group.id,
                actor_id=current_user.id,
                event_type="group_created",
                message=f"{current_user.name} created the group",
            )
            db.commit()
            group = candidate_group
            break
        except IntegrityError:
            db.rollback()

    if group is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not generate a unique group code",
        )

    db.refresh(group)
    return build_group_detail(db, group, current_user.id)


@router.get("", response_model=list[GroupSummaryResponse])
def list_my_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GroupSummaryResponse]:
    """List all groups that the current authenticated user belongs to."""
    member_counts_subquery = (
        select(
            GroupMember.group_id,
            func.count(GroupMember.user_id).label("member_count"),
        )
        .group_by(GroupMember.group_id)
        .subquery()
    )

    rows = db.execute(
        select(Group, GroupMember, member_counts_subquery.c.member_count)
        .join(GroupMember, Group.id == GroupMember.group_id)
        .join(member_counts_subquery, Group.id == member_counts_subquery.c.group_id)
        .where(GroupMember.user_id == current_user.id)
        .order_by(Group.created_at.desc())
    ).all()

    if not rows:
        return []

    group_ids = [group.id for group, _, _ in rows]
    unread_by_group = _fetch_unread_activity_counts(db, current_user.id, group_ids)
    balances_by_group = get_user_net_balances_by_group(db, current_user.id, group_ids)

    result: list[GroupSummaryResponse] = []
    for group, membership, member_count in rows:
        result.append(
            GroupSummaryResponse(
                id=group.id,
                name=group.name,
                description=group.description,
                join_code=group.join_code,
                my_role=membership.role,  # type: ignore[arg-type]
                created_by=group.created_by,
                created_at=group.created_at,
                member_count=member_count,
                unread_activity_count=unread_by_group.get(group.id, 0),
                my_net_balance_paise=balances_by_group.get(group.id, 0),
            )
        )
    return result


@router.get("/{group_id}", response_model=GroupDetailResponse)
def get_group_detail(
    group: Group = Depends(require_group_member),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupDetailResponse:
    """Return group metadata, active members, and admin-only pending requests/invites."""
    return build_group_detail(db, group, current_user.id)


@router.post("/{group_id}/join-code/regenerate")
def regenerate_group_join_code(
    group: Group = Depends(require_group_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Rotate the group's join code (owner or co-admin only)."""
    for _ in range(10):
        group.join_code = _generate_unique_join_code(db)
        db.add(group)
        try:
            db.commit()
            db.refresh(group)
            return {"join_code": group.join_code}
        except IntegrityError:
            db.rollback()
            group = db.get(Group, group.id) or group
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not generate a unique group code",
    )
