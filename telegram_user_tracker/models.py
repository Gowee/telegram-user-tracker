from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional, Sequence, Union

from telethon.extensions import BinaryReader
from telethon.tl.types import User

TL_VECTOR_ID = 0x1CB5C415
LEGACY_BLOCKED_USER_ID = 0xF0F0F0F0
LEGACY_USER_LAYER139_ID = 0x3FF6ECB0

STORAGE_VERSION = 1
DEFAULT_BLOCKED_USERS: bytes = b'{"version":1,"users":[]}'


def _normalize_datetime(
    value: Union[datetime, int, float, str, None],
) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return (
            value.astimezone(timezone.utc)
            if value.tzinfo is not None
            else value.replace(tzinfo=timezone.utc)
        )
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str):
        dt = datetime.fromisoformat(value)
        return (
            dt.astimezone(timezone.utc)
            if dt.tzinfo is not None
            else dt.replace(tzinfo=timezone.utc)
        )
    raise TypeError(f"Unsupported datetime value: {type(value)!r}")


@dataclass
class TrackedUser:
    """Layer-independent representation of a tracked Telegram user."""

    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    username: Optional[str] = None
    deleted: bool = False
    date_blocked: Optional[datetime] = None

    @classmethod
    def from_tl_user(
        cls,
        user: User,
        date_blocked: Union[datetime, int, float, str, None] = None,
    ) -> "TrackedUser":
        return cls(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            username=user.username,
            deleted=bool(user.deleted),
            date_blocked=_normalize_datetime(date_blocked),
        )

    def to_dict(self, compact: bool = False) -> Dict[str, Any]:
        ts = (
            int(self.date_blocked.timestamp())
            if self.date_blocked is not None
            else None
        )
        if not compact:
            return {
                "id": self.id,
                "first_name": self.first_name,
                "last_name": self.last_name,
                "username": self.username,
                "deleted": self.deleted,
                "date_blocked": ts,
            }
        data: Dict[str, Any] = {"id": self.id}
        if self.first_name is not None:
            data["first_name"] = self.first_name
        if self.last_name is not None:
            data["last_name"] = self.last_name
        if self.username is not None:
            data["username"] = self.username
        if self.deleted:
            data["deleted"] = True
        if ts is not None:
            data["date_blocked"] = ts
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrackedUser":
        return cls(
            id=int(data["id"]),
            first_name=data.get("first_name"),
            last_name=data.get("last_name"),
            username=data.get("username"),
            deleted=bool(data.get("deleted", False)),
            date_blocked=_normalize_datetime(data.get("date_blocked")),
        )


def serialize_tracked_users(users: Sequence[TrackedUser]) -> bytes:
    payload = {
        "version": STORAGE_VERSION,
        "users": [user.to_dict(compact=True) for user in users],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


def _skip_legacy_photo(reader: BinaryReader) -> None:
    ctor = reader.read_int(signed=False)
    if ctor == 0x4F11BAE1:  # UserProfilePhotoEmpty
        return
    if ctor == 0x82D1F706:  # UserProfilePhoto (layer 125-139)
        pflags = reader.read_int()
        reader.read_long()  # photo_id
        if pflags & 2:
            reader.tgread_bytes()  # stripped_thumb
        reader.read_int()  # dc_id
        return
    raise ValueError(f"Unsupported legacy UserProfilePhoto constructor: {ctor:#x}")


def _skip_legacy_status(reader: BinaryReader) -> None:
    ctor = reader.read_int(signed=False)
    if ctor in (
        0x09D05049,  # UserStatusEmpty
        0xE26F42F1,  # UserStatusRecently (pre-by_me)
        0x07BF09FC,  # UserStatusLastWeek (pre-by_me)
        0x77EBC742,  # UserStatusLastMonth (pre-by_me)
    ):
        return
    if ctor in (
        0xEDB93949,  # UserStatusOnline
        0x008C703F,  # UserStatusOffline
        0x7B197DC8,  # UserStatusRecently (with flags)
        0x541A1D1A,  # UserStatusLastWeek (with flags)
        0x65899777,  # UserStatusLastMonth (with flags)
    ):
        reader.read_int()
        return
    raise ValueError(f"Unsupported legacy UserStatus constructor: {ctor:#x}")


def _read_legacy_user_layer139(reader: BinaryReader) -> TrackedUser:
    flags = reader.read_int()
    deleted = bool(flags & 8192)
    user_id = reader.read_long()
    if flags & 1:
        reader.read_long()  # access_hash
    first_name = reader.tgread_string() if (flags & 2) else None
    last_name = reader.tgread_string() if (flags & 4) else None
    username = reader.tgread_string() if (flags & 8) else None
    if flags & 16:
        reader.tgread_string()  # phone
    if flags & 32:
        _skip_legacy_photo(reader)
    if flags & 64:
        _skip_legacy_status(reader)
    if flags & 16384:
        reader.read_int()  # bot_info_version
    if flags & 262144:
        vec_id = reader.read_int(signed=False)
        if vec_id != TL_VECTOR_ID:
            raise ValueError(f"Expected TL vector for restriction_reason: {vec_id:#x}")
        for _ in range(reader.read_int()):
            rctor = reader.read_int(signed=False)
            if rctor != 0xD072ACB4:
                raise ValueError(
                    f"Unsupported RestrictionReason constructor: {rctor:#x}"
                )
            reader.tgread_string()
            reader.tgread_string()
            reader.tgread_string()
    if flags & 524288:
        reader.tgread_string()  # bot_inline_placeholder
    if flags & 4194304:
        reader.tgread_string()  # lang_code
    return TrackedUser(
        id=user_id,
        first_name=first_name,
        last_name=last_name,
        username=username,
        deleted=deleted,
    )


def _deserialize_legacy_blocked_vector(data: bytes) -> List[TrackedUser]:
    reader = BinaryReader(data)
    vec_id = reader.read_int(signed=False)
    if vec_id != TL_VECTOR_ID:
        raise ValueError(f"Expected TL vector constructor, got {vec_id:#x}")
    count = reader.read_int()
    users: List[TrackedUser] = []
    for _ in range(count):
        item_ctor = reader.read_int(signed=False)
        if item_ctor != LEGACY_BLOCKED_USER_ID:
            raise ValueError(
                f"Expected legacy BlockedUser constructor {LEGACY_BLOCKED_USER_ID:#x}, got {item_ctor:#x}"
            )
        user_ctor = reader.read_int(signed=False)
        if user_ctor == LEGACY_USER_LAYER139_ID:
            user = _read_legacy_user_layer139(reader)
        else:
            raise ValueError(
                f"Unsupported legacy User constructor in stored data: {user_ctor:#x}"
            )
        date_ts = reader.read_long(signed=False)
        user.date_blocked = (
            datetime.fromtimestamp(date_ts, tz=timezone.utc) if date_ts else None
        )
        users.append(user)
    return users


def deserialize_tracked_users(data: bytes) -> List[TrackedUser]:
    stripped = data.lstrip()
    if stripped.startswith((b"{", b"[")):
        parsed = json.loads(stripped.decode("utf-8"))
        if isinstance(parsed, dict):
            version = parsed.get("version", 1)
            if version != STORAGE_VERSION:
                raise ValueError(
                    f"Unsupported tracked users storage version: {version}"
                )
            raw_users = parsed.get("users", [])
        elif isinstance(parsed, list):
            raw_users = parsed
        else:
            raise ValueError("Invalid JSON payload for tracked users")
        return [TrackedUser.from_dict(item) for item in raw_users]
    return _deserialize_legacy_blocked_vector(data)
