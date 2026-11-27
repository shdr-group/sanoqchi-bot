"""Understanding membership changes — pure functions (covered by tests)."""

INSIDE = {"member", "administrator", "creator"}


def is_inside(status: str, is_member: bool | None = None) -> bool:
    if status in INSIDE:
        return True
    if status == "restricted":
        return bool(is_member)
    return False


def change(old_status: str, old_is_member, new_status: str, new_is_member) -> str | None:
    """'joined', 'left' or None (e.g. a mute or a promotion to admin is not a join)."""
    a = is_inside(old_status, old_is_member)
    b = is_inside(new_status, new_is_member)
    if not a and b:
        return "joined"
    if a and not b:
        return "left"
    return None


def who_invited(member_id: int, member_is_bot: bool, from_id: int, from_is_bot: bool,
                has_link: bool, link_created_by_bot: bool, link_owner: int | None,
                via_request: bool) -> tuple[int | None, str]:
    """Works out who invited the new member. Returns (inviter_id or None, method)."""
    if member_is_bot:
        return None, "bot"
    if has_link:
        if link_created_by_bot and link_owner and link_owner != member_id:
            return link_owner, "link"
        return None, "other-link"
    if via_request:
        # an admin approved a join request — that does not count as the admin inviting them
        return None, "request"
    if from_id != member_id and not from_is_bot:
        return from_id, "added"
    return None, "self"
