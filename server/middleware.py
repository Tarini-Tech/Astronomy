"""ASGI middleware that refuses request bodies over MAX_BODY_BYTES.

Checks Content-Length up front, then reads and counts the body itself, so a
chunked body without a length cannot get past the cap either.
"""
from __future__ import annotations

import json

from .limits import MAX_BODY_BYTES

_TOO_LARGE = json.dumps({"error": "body_too_large"}).encode()


class BodyLimit:
    def __init__(self, app, limit: int = MAX_BODY_BYTES):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for name, value in scope.get("headers", ()):
            if name == b"content-length":
                try:
                    too_big = int(value) > self.limit
                except ValueError:
                    too_big = True
                if too_big:
                    return await _reject(send)
        # Read the whole body (at most limit bytes) before the app sees it,
        # then replay it. A body that runs past the limit is refused here.
        chunks, seen, more = [], 0, True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return   # client went away
            chunk = message.get("body", b"")
            seen += len(chunk)
            if seen > self.limit:
                return await _reject(send)
            chunks.append(chunk)
            more = message.get("more_body", False)
        body, replayed = b"".join(chunks), False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


async def _reject(send):
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(_TOO_LARGE)).encode())]})
    await send({"type": "http.response.body", "body": _TOO_LARGE})
