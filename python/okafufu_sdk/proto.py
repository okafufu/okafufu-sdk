from __future__ import annotations

import typing as T

import msgspec
from msgspec import UNSET, UnsetType

_T = T.TypeVar("_T")


class Error(Exception):
    def __init__(
        self,
        status: int | None,
        msgs: list[str],
        data: T.Any = None,
        *,
        code: str | None = None,
        raw: bytes = b"",
        path: str = "",
    ) -> None:
        self.status = status
        self.msgs = msgs
        self.code = code if code is not None else (msgs[0] if msgs else None)
        self.data = data
        self.raw = raw
        self.path = path
        head = (
            f"HTTP {status} {path}".strip()
            if status is not None
            else path or "connection error"
        )
        detail = ", ".join(msgs) if msgs else "request failed"
        preview = f" | body={raw[:200].decode('utf-8', 'replace')!r}" if raw else ""
        super().__init__(f"{head}: {detail}{preview}")


class ErrorAuth(Error):
    pass


class ErrorInvalid(Error):
    pass


class ErrorConflict(Error):
    pass


class ErrorRateLimit(Error):
    pass


class ErrorConnection(Error):
    pass


class ArpcStruct(msgspec.Struct, T.Generic[_T]):
    msgs: list[str]
    data: _T


#########################################################
# INPUT
#########################################################


class TestOut(msgspec.Struct):
    ok: bool


class UploadSession(msgspec.Struct):
    storage_token: str
    files: list[dict[str, T.Any]] = []


class UploadResult(msgspec.Struct):
    storage_token: str
    file_id: str


class BatchReceipt(msgspec.Struct):
    index: int
    status: str
    id: str | None = None
    version: int | None = None
    username: str | None = None
    msgs: list[str] = []


class BatchOut(msgspec.Struct):
    items: list[BatchReceipt]


class UserSocialInput(msgspec.Struct, forbid_unknown_fields=True):
    url: str
    reachnum: int | None = None


class UserItem(msgspec.Struct, kw_only=True, omit_defaults=True):
    user_id: str | int | UnsetType = UNSET
    aux_id: str | UnsetType = UNSET
    username: str | UnsetType = UNSET
    display_name: str | UnsetType = UNSET
    bio: str | None | UnsetType = UNSET
    location: str | None | UnsetType = UNSET
    website: str | None | UnsetType = UNSET
    social_media: dict[str, UserSocialInput] | UnsetType = UNSET
    metadata: dict[str, T.Any] | UnsetType = UNSET
    storage_token: str | UnsetType = UNSET
    version: int | UnsetType = UNSET


class UserBatchIn(msgspec.Struct, kw_only=True, omit_defaults=True):
    items: list[UserItem]
    on_conflict: T.Literal["skip", "update"] = "skip"


class PostMedia(msgspec.Struct):
    image_ids: list[str | int] = []


class PostItem(msgspec.Struct, kw_only=True, omit_defaults=True):
    post_id: str | int | UnsetType = UNSET
    aux_id: str | UnsetType = UNSET
    username: str | UnsetType = UNSET
    kind: str | UnsetType = UNSET
    content: str | UnsetType = UNSET
    price: float | None | UnsetType = UNSET
    media: PostMedia | UnsetType = UNSET
    metadata: dict[str, T.Any] | UnsetType = UNSET
    storage_token: str | UnsetType = UNSET
    is_public: bool | UnsetType = UNSET
    version: int | UnsetType = UNSET


class PostBatchIn(msgspec.Struct, kw_only=True, omit_defaults=True):
    items: list[PostItem]
    on_conflict: T.Literal["skip", "update"] = "skip"


class PlacementItem(msgspec.Struct, kw_only=True, omit_defaults=True):
    placement_id: str | int | UnsetType = UNSET
    aux_id: str | UnsetType = UNSET
    metadata: dict[str, T.Any] | UnsetType = UNSET
    storage_token: str | UnsetType = UNSET
    version: int | UnsetType = UNSET


class PlacementBatchIn(msgspec.Struct, kw_only=True, omit_defaults=True):
    items: list[PlacementItem]
    on_conflict: T.Literal["skip", "update"] = "skip"


#########################################################
# OUTPUT
#########################################################


class SearchOut(msgspec.Struct, T.Generic[_T]):
    items: list[_T]
    has_more: bool = False
    next_cursor: str | None = None
    total_count: int | None = None


class UserContact(msgspec.Struct):
    email: str | None = None
    phone: str | None = None


class UserSocialHit(msgspec.Struct):
    url: str
    reachnum: int | None = None
    display_name: str | None = None
    is_verified: bool | None = None


class UserHit(msgspec.Struct):
    user_id: str
    aux_id: str | None = None
    version: int | None = None
    username: str | None = None
    display_name: str | None = None
    bio: str | None = None
    location: str | None = None
    website: str | None = None
    image_url: str | None = None
    reachnum: int | None = None
    social_media: dict[str, UserSocialHit] = {}
    metadata: dict[str, T.Any] = {}
    contact: UserContact | None = None
    updated_at: str | None = None


class PostHit(msgspec.Struct):
    post_id: str
    user_id: str | None = None
    aux_id: str | None = None
    version: int | None = None
    username: str | None = None
    kind: str | None = None
    content: str | None = None
    price: float | None = None
    is_public: bool | None = None
    image_urls: list[str] = []
    metadata: dict[str, T.Any] = {}
    owner: UserHit | None = None
    updated_at: str | None = None

    @property
    def currency(self) -> str | None:
        val = self.metadata.get("currency")
        return val if isinstance(val, str) else None


class PlacementHit(msgspec.Struct):
    placement_id: str
    aux_id: str | None = None
    version: int | None = None
    where_username: str | None = None
    advertiser: str | None = None
    image_url: str | None = None
    post_ids: list[str] = []
    metadata: dict[str, T.Any] = {}
    where_user: UserHit | None = None
    advertiser_user: UserHit | None = None
    updated_at: str | None = None

    @property
    def first_seen_at(self) -> str | None:
        obs = self.metadata.get("observation")
        val = obs.get("first_seen_at") if isinstance(obs, dict) else None
        return val if isinstance(val, str) else None


class _SearchIn(msgspec.Struct, kw_only=True, omit_defaults=True):
    q: str | UnsetType = UNSET
    location: str | UnsetType = UNSET
    meta: dict[str, T.Any] | UnsetType = UNSET
    missing: list[str] | UnsetType = UNSET
    present: list[str] | UnsetType = UNSET
    updated_after: str | UnsetType = UNSET
    updated_before: str | UnsetType = UNSET
    sort: str | UnsetType = UNSET
    limit: int = 20
    cursor: str | UnsetType = UNSET
    include: list[str] | UnsetType = UNSET


class UserSearchIn(
    _SearchIn, kw_only=True, omit_defaults=True, tag="user", tag_field="entity"
):
    platforms: list[str] | UnsetType = UNSET
    min_reach: int | UnsetType = UNSET
    max_reach: int | UnsetType = UNSET


class PostSearchIn(
    _SearchIn, kw_only=True, omit_defaults=True, tag="post", tag_field="entity"
):
    kind: str | UnsetType = UNSET
    types: list[str] | UnsetType = UNSET
    username: str | UnsetType = UNSET
    currency: str | UnsetType = UNSET
    min_price: float | UnsetType = UNSET
    max_price: float | UnsetType = UNSET
    min_reach: int | UnsetType = UNSET
    max_reach: int | UnsetType = UNSET


class PlacementSearchIn(
    _SearchIn,
    kw_only=True,
    omit_defaults=True,
    tag="placement",
    tag_field="entity",
):
    advertiser: str | UnsetType = UNSET
    where: str | UnsetType = UNSET
    types: list[str] | UnsetType = UNSET
    seen_after: str | UnsetType = UNSET
    seen_before: str | UnsetType = UNSET
    has_posts: bool | UnsetType = UNSET
