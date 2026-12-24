from __future__ import annotations

import hashlib
import os
import random
import time
import typing as T
import uuid
from functools import lru_cache
from pathlib import Path

import httpx
import msgspec

from . import proto

_T = T.TypeVar("_T")
_ReqT = T.TypeVar("_ReqT", bound=msgspec.Struct)

DEFAULT_BASE_URL = "https://www.okafufu.com/api/v1"
DEFAULT_UPLOAD_URL = "https://usercontent.okafufu.com/upload"
DEFAULT_USER_AGENT = "okafufu-sdk-python/0.1.0"

_DEC_ERR = msgspec.json.Decoder(proto.ArpcStruct[T.Any])
_ENC = msgspec.json.Encoder()
_READ_RETRY_STATUS = frozenset({429, 502, 503, 504})
_RETRY_STATUS = _READ_RETRY_STATUS | {409}
_ERR_MAP: dict[int, type[proto.Error]] = {
    401: proto.ErrorAuth,
    403: proto.ErrorAuth,
    409: proto.ErrorConflict,
    422: proto.ErrorInvalid,
    429: proto.ErrorRateLimit,
    502: proto.ErrorConnection,
    503: proto.ErrorConnection,
    504: proto.ErrorConnection,
}


def make_key(namespace: str, *parts: T.Any) -> str:
    h = hashlib.blake2b(digest_size=16)
    h.update(namespace.encode("utf-8"))
    for p in parts:
        h.update(b"\x1f")
        h.update(str(p).encode("utf-8"))
    return f"{namespace}_{h.hexdigest()}"


@lru_cache(maxsize=None)
def _decoder(tp: type[_T]) -> msgspec.json.Decoder[proto.ArpcStruct[_T]]:
    return msgspec.json.Decoder(proto.ArpcStruct[tp])  # type: ignore[valid-type]


def _decode(raw: bytes, status: int, tp: type[_T], path: str = "") -> _T:
    if status >= 400:
        err_cls = _ERR_MAP.get(status, proto.Error)
        try:
            err = _DEC_ERR.decode(raw)
            raise err_cls(status, err.msgs, err.data, raw=raw, path=path)
        except msgspec.DecodeError:
            raise err_cls(status, [], raw=raw, path=path) from None
    try:
        env = _decoder(tp).decode(raw)
    except msgspec.DecodeError as e:
        raise proto.Error(
            status, [f"invalid response schema: {e}"], raw=raw, path=path
        ) from None
    if env.data is None:
        raise proto.Error(status, env.msgs, raw=raw, path=path)
    return env.data


def _retry_delay(attempt: int, r: httpx.Response | None) -> float:
    if r is not None:
        ra = r.headers.get("retry-after")
        if ra is not None:
            try:
                return min(max(float(ra), 0.0), 30.0)
            except ValueError:
                pass
    return (0.25 * (1 << attempt)) + random.uniform(0.0, 0.15)


class SearchPage(T.Generic[_T]):
    __slots__ = ("items", "has_more", "next_cursor", "total_count", "_fetch")

    def __init__(
        self,
        out: proto.SearchOut[_T],
        fetch: T.Callable[[str], SearchPage[_T]],
    ) -> None:
        self.items: list[_T] = out.items
        self.has_more: bool = out.has_more
        self.next_cursor: str | None = out.next_cursor
        self.total_count: int | None = out.total_count
        self._fetch = fetch

    def next_page(self) -> SearchPage[_T] | None:
        if not self.has_more or not self.next_cursor:
            return None
        return self._fetch(self.next_cursor)

    def iter_pages(self) -> T.Iterator[SearchPage[_T]]:
        seen: str | None = None
        page: SearchPage[_T] | None = self
        while page is not None:
            yield page
            cur = page.next_cursor
            if not page.has_more or not cur or cur == seen:
                break
            seen = cur
            page = page._fetch(cur)

    def iter_items(self) -> T.Iterator[_T]:
        for page in self.iter_pages():
            yield from page.items


class OkafufuClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        upload_url: str | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 10.0,
        max_retries: int = 2,
        http: httpx.Client | None = None,
    ) -> None:
        key = api_key or os.environ.get("OKAFUFU_API_KEY", "")
        if not key:
            raise ValueError("api_key is required")
        if not user_agent or not user_agent.strip():
            raise ValueError("user_agent must be non-empty")

        self._base = base_url.rstrip("/")
        if upload_url is not None:
            self._upload: str | None = upload_url.rstrip("/")
        elif self._base == DEFAULT_BASE_URL:
            self._upload = DEFAULT_UPLOAD_URL
        else:
            self._upload = None

        self._max_retries = max(0, max_retries)
        self._owns_http = http is None
        self._http = http or httpx.Client(
            headers={
                "X-Api-Key": key,
                "User-Agent": user_agent.strip(),
            },
            timeout=timeout,
        )

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> OkafufuClient:
        return self

    def __exit__(self, *_: T.Any) -> None:
        self.close()

    def raw_post(
        self,
        path: str,
        payload: T.Any = None,
        *,
        idempotency_key: str | None = None,
        retry: bool = False,
    ) -> httpx.Response:
        url = f"{self._base}{path}"
        headers: dict[str, str] = {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = (
                payload
                if isinstance(payload, (bytes, bytearray))
                else _ENC.encode(payload)
            )
        attempts = (self._max_retries + 1) if (idempotency_key or retry) else 1
        retry_codes = _RETRY_STATUS if idempotency_key else _READ_RETRY_STATUS
        for i in range(attempts):
            r: httpx.Response | None = None
            try:
                r = self._http.post(url, content=body, headers=headers)
            except httpx.TransportError as e:
                if i + 1 >= attempts:
                    raise proto.ErrorConnection(None, [str(e)], path=path) from None
            else:
                if r.status_code not in retry_codes or i + 1 >= attempts:
                    return r
            time.sleep(_retry_delay(i, r))
        raise proto.ErrorConnection(None, ["max retries exceeded"], path=path)

    def _post(
        self,
        path: str,
        payload: T.Any,
        tp: type[_T],
        *,
        idempotency_key: str | None = None,
        retry: bool = False,
    ) -> _T:
        key = idempotency_key or (
            uuid.uuid4().hex if payload is not None and not retry else None
        )
        r = self.raw_post(path, payload, idempotency_key=key, retry=retry)
        return _decode(r.content, r.status_code, tp, path)

    def test(self) -> proto.TestOut:
        return self._post("/test", None, proto.TestOut, retry=True)

    def upload_session_create(self) -> proto.UploadSession:
        return self._post("/upload-sessions", None, proto.UploadSession)

    def upload_file(
        self,
        source: str | Path | bytes | bytearray | T.BinaryIO,
        *,
        filename: str = "upload.jpg",
        content_type: str = "image/jpeg",
    ) -> proto.UploadResult:
        if not self._upload:
            raise ValueError("upload_url is required when using a custom base_url")
        sess = self.upload_session_create()
        upload_path = f"{self._upload}/{sess.storage_token}"
        if isinstance(source, (str, Path)):
            p = Path(source)
            name = p.name
            with p.open("rb") as f:
                r = self._send_upload(upload_path, name, f, content_type)
        elif isinstance(source, (bytes, bytearray)):
            name = filename
            data = bytes(source) if isinstance(source, bytearray) else source
            r = self._send_upload(upload_path, name, data, content_type)
        else:
            name = Path(getattr(source, "name", filename)).name or filename
            r = self._send_upload(upload_path, name, source, content_type)

        if r.status_code >= 400:
            err_cls = _ERR_MAP.get(r.status_code, proto.Error)
            raise err_cls(r.status_code, [], raw=r.content, path=upload_path)
        if not r.content:
            return proto.UploadResult(storage_token=sess.storage_token, file_id=name)
        try:
            raw_body = msgspec.json.decode(r.content)
        except msgspec.DecodeError as e:
            raise proto.Error(
                r.status_code,
                [f"invalid upload response: {e}"],
                raw=r.content,
                path=upload_path,
            ) from None
        obj = (
            raw_body.get("file") or raw_body.get("data") or raw_body
            if isinstance(raw_body, dict)
            else {}
        )
        file_id = str(
            obj.get("image_id")
            or obj.get("name")
            or obj.get("uuid")
            or obj.get("filename")
            or obj.get("id")
            or name
        )
        return proto.UploadResult(storage_token=sess.storage_token, file_id=file_id)

    def _send_upload(
        self, url: str, name: str, data: bytes | T.BinaryIO, content_type: str
    ) -> httpx.Response:
        try:
            return self._http.post(url, files={"file": (name, data, content_type)})
        except httpx.TransportError as e:
            raise proto.ErrorConnection(None, [str(e)], path=url) from None

    def _batch_upsert(
        self,
        path: str,
        items: T.Any,
        item_cls: type[T.Any],
        batch_cls: type[T.Any],
        *,
        on_conflict: str = "skip",
        idempotency_key: str | None = None,
    ) -> proto.BatchOut:
        batch = [items] if isinstance(items, item_cls) else list(items)
        n = len(batch)
        out: list[proto.BatchReceipt] = []
        replace = msgspec.structs.replace
        for off in range(0, n, 100):
            chunk = batch[off : off + 100]
            key = (
                make_key(idempotency_key, off)
                if idempotency_key and n > 100
                else idempotency_key
            )
            res = self._post(
                path,
                batch_cls(items=chunk, on_conflict=on_conflict),
                proto.BatchOut,
                idempotency_key=key,
            )
            if off:
                out.extend(replace(r, index=off + r.index) for r in res.items)
            else:
                out.extend(res.items)
        return proto.BatchOut(items=out)

    def placement_upsert(
        self,
        items: proto.PlacementItem | T.Sequence[proto.PlacementItem],
        *,
        on_conflict: str = "skip",
        idempotency_key: str | None = None,
    ) -> proto.BatchOut:
        return self._batch_upsert(
            "/batch/placements",
            items,
            proto.PlacementItem,
            proto.PlacementBatchIn,
            on_conflict=on_conflict,
            idempotency_key=idempotency_key,
        )

    def post_upsert(
        self,
        items: proto.PostItem | T.Sequence[proto.PostItem],
        *,
        on_conflict: str = "skip",
        idempotency_key: str | None = None,
    ) -> proto.BatchOut:
        return self._batch_upsert(
            "/batch/posts",
            items,
            proto.PostItem,
            proto.PostBatchIn,
            on_conflict=on_conflict,
            idempotency_key=idempotency_key,
        )

    def user_upsert(
        self,
        items: proto.UserItem | T.Sequence[proto.UserItem],
        *,
        on_conflict: str = "skip",
        idempotency_key: str | None = None,
    ) -> proto.BatchOut:
        return self._batch_upsert(
            "/batch/users",
            items,
            proto.UserItem,
            proto.UserBatchIn,
            on_conflict=on_conflict,
            idempotency_key=idempotency_key,
        )

    def _search(self, req: _ReqT, hit_cls: type[_T]) -> SearchPage[_T]:
        out_cls = proto.SearchOut[hit_cls]  # type: ignore[valid-type]
        out = self._post("/search", req, out_cls, retry=True)
        return SearchPage(
            out,
            lambda cursor: self._search(
                msgspec.structs.replace(req, cursor=cursor), hit_cls
            ),
        )

    def user_search(
        self, query: proto.UserSearchIn | None = None
    ) -> SearchPage[proto.UserHit]:
        return self._search(query or proto.UserSearchIn(), proto.UserHit)

    def post_search(
        self, query: proto.PostSearchIn | None = None
    ) -> SearchPage[proto.PostHit]:
        return self._search(query or proto.PostSearchIn(), proto.PostHit)

    def placement_search(
        self, query: proto.PlacementSearchIn | None = None
    ) -> SearchPage[proto.PlacementHit]:
        return self._search(query or proto.PlacementSearchIn(), proto.PlacementHit)


Client = OkafufuClient
