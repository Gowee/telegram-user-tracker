from typing import AsyncGenerator

from telethon.tl.types import User, contacts as types
from telethon.tl.functions import contacts as requests
from telethon.tl.functions.messages import GetCommonChatsRequest
from telethon.hints import EntitiesLike

from .client import client
from .models import TrackedUser


async def get_blocked(offset: int = 0, limit: int = 100) -> types.Blocked:
    return await client(requests.GetBlockedRequest(offset, limit))


async def iter_blocked(
    offset: int = 0, _chunk_size: int = 100
) -> AsyncGenerator[TrackedUser, None]:
    while True:
        d = await get_blocked(offset, _chunk_size)
        dates = {
            blocked.peer_id.user_id: blocked.date
            for blocked in d.blocked
            if hasattr(blocked.peer_id, "user_id")
        }
        for user in d.users:
            if isinstance(user, User):
                yield TrackedUser.from_tl_user(user, dates.get(user.id))
        if (
            not isinstance(d, types.BlockedSlice)
            or not d.blocked
            or (offset := offset + len(d.blocked)) >= d.count
        ):
            break


async def block(user: EntitiesLike) -> bool:
    return await client(requests.BlockRequest(user))


async def unblock(user: EntitiesLike) -> bool:
    return await client(requests.UnblockRequest(user))


async def get_common_groups(user: EntitiesLike):
    result = await client(GetCommonChatsRequest(user_id=user, max_id=0, limit=128))
    return result.chats
