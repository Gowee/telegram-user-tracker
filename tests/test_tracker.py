from datetime import datetime, timezone
import struct

from telethon.tl.types import User
import telethon.tl.alltlobjects

from telegram_user_tracker.models import (
    DEFAULT_BLOCKED_USERS,
    LEGACY_BLOCKED_USER_ID,
    LEGACY_USER_LAYER139_ID,
    TL_VECTOR_ID,
    TrackedUser,
    deserialize_tracked_users,
    serialize_tracked_users,
)


def _pack_tl_bytes(data: bytes) -> bytes:
    length = len(data)
    if length < 254:
        header = bytes([length])
        total = 1 + length
    else:
        header = b"\xfe" + length.to_bytes(3, "little")
        total = 4 + length
    padding = (-total) % 4
    return header + data + (b"\x00" * padding)


def _pack_tl_string(text: str) -> bytes:
    return _pack_tl_bytes(text.encode("utf-8"))


def _build_legacy_layer139_user(
    user_id: int,
    first_name: str = None,
    last_name: str = None,
    username: str = None,
    deleted: bool = False,
    with_photo: bool = False,
    status_bytes: bytes = b"",
    with_restriction: bool = False,
) -> bytes:
    flags = 0
    if deleted:
        flags |= 8192
    flags |= 1  # access_hash
    if first_name is not None:
        flags |= 2
    if last_name is not None:
        flags |= 4
    if username is not None:
        flags |= 8
    if with_photo:
        flags |= 32
    if status_bytes:
        flags |= 64
    if with_restriction:
        flags |= 262144

    parts = [
        struct.pack("<IIq", LEGACY_USER_LAYER139_ID, flags, user_id),
        struct.pack("<q", 987654321012345),  # access_hash
    ]
    if first_name is not None:
        parts.append(_pack_tl_string(first_name))
    if last_name is not None:
        parts.append(_pack_tl_string(last_name))
    if username is not None:
        parts.append(_pack_tl_string(username))
    if with_photo:
        # UserProfilePhoto 0x82d1f706 with stripped_thumb (flag 2)
        parts.append(
            struct.pack("<IIq", 0x82D1F706, 2, 1122334455)
            + _pack_tl_bytes(b"\x01\x08\x08abc")
            + struct.pack("<i", 5)
        )
    if status_bytes:
        parts.append(status_bytes)
    if with_restriction:
        parts.append(
            struct.pack("<III", TL_VECTOR_ID, 1, 0xD072ACB4)
            + _pack_tl_string("all")
            + _pack_tl_string("spam")
            + _pack_tl_string("blocked")
        )
    return b"".join(parts)


def test_no_tlobjects_monkeypatch():
    assert telethon.tl.alltlobjects.tlobjects.get(LEGACY_BLOCKED_USER_ID) is None


def test_default_empty_roundtrip():
    assert deserialize_tracked_users(DEFAULT_BLOCKED_USERS) == []
    assert serialize_tracked_users([]) == DEFAULT_BLOCKED_USERS


def test_tracked_users_json_roundtrip():
    ts = datetime(2025, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    users = [
        TrackedUser(
            id=123456789012,
            first_name="Alice",
            last_name="Smith",
            username="alice",
            deleted=False,
            date_blocked=ts,
        ),
        TrackedUser(
            id=999,
            first_name=None,
            last_name=None,
            username=None,
            deleted=True,
            date_blocked=None,
        ),
    ]
    encoded = serialize_tracked_users(users)
    decoded = deserialize_tracked_users(encoded)
    assert decoded == users


def test_import_legacy_exported_json_list():
    raw = (
        b'[{"id": 42, "first_name": "Bob", "last_name": null, '
        b'"username": "bob", "deleted": false, "date_blocked": 1700000000, '
        b'"access_hash": 123, "restricted": null, "photo": null}]'
    )
    decoded = deserialize_tracked_users(raw)
    assert decoded == [
        TrackedUser(
            id=42,
            first_name="Bob",
            last_name=None,
            username="bob",
            deleted=False,
            date_blocked=datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc),
        )
    ]


def test_deserialize_legacy_layer139_tl_vector():
    ts1 = 1659590000
    ts2 = 1640000000
    u1 = _build_legacy_layer139_user(
        user_id=10000000001,
        first_name="Alice",
        last_name="Wang",
        username="alice_w",
        deleted=False,
        with_photo=True,
        status_bytes=struct.pack("<I", 0xE26F42F1),  # old UserStatusRecently
        with_restriction=True,
    )
    u2 = _build_legacy_layer139_user(
        user_id=20000000002,
        first_name=None,
        deleted=True,
        with_photo=False,
        status_bytes=struct.pack("<Ii", 0x008C703F, 1639999999),  # UserStatusOffline
    )
    payload = (
        struct.pack("<II", TL_VECTOR_ID, 2)
        + struct.pack("<I", LEGACY_BLOCKED_USER_ID)
        + u1
        + struct.pack("<Q", ts1)
        + struct.pack("<I", LEGACY_BLOCKED_USER_ID)
        + u2
        + struct.pack("<Q", ts2)
    )
    decoded = deserialize_tracked_users(payload)
    assert decoded == [
        TrackedUser(
            id=10000000001,
            first_name="Alice",
            last_name="Wang",
            username="alice_w",
            deleted=False,
            date_blocked=datetime.fromtimestamp(ts1, tz=timezone.utc),
        ),
        TrackedUser(
            id=20000000002,
            first_name=None,
            last_name=None,
            username=None,
            deleted=True,
            date_blocked=datetime.fromtimestamp(ts2, tz=timezone.utc),
        ),
    ]


def test_from_tl_user():
    tl_user = User(
        id=55555,
        first_name="Charlie",
        last_name=None,
        username="charlie",
        deleted=False,
    )
    dt = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    tracked = TrackedUser.from_tl_user(tl_user, dt)
    assert tracked == TrackedUser(
        id=55555,
        first_name="Charlie",
        last_name=None,
        username="charlie",
        deleted=False,
        date_blocked=dt,
    )
