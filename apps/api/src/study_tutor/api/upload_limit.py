import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from study_tutor.errors import PayloadTooLargeError

UPLOAD_PATH = "/api/documents"
# A multipart body is a little larger than the file inside it.
MULTIPART_OVERHEAD = 64 * 1024


class UploadLimitMiddleware:
    """Caps the body of `POST /api/documents` before FastAPI spools it to temporary storage.

    FastAPI parses the multipart form before it resolves the auth dependency, so without this an
    unauthenticated request of any size would be written to disk (or tmpfs) before the 401.
    A declared Content-Length over the limit is refused without reading the body; a chunked body
    is counted as it arrives and refused once it passes the limit.
    """

    def __init__(self, app: ASGIApp, *, max_upload_mb: int) -> None:
        self.app = app
        self.max_bytes = max_upload_mb * 1024 * 1024 + MULTIPART_OVERHEAD
        self.error = PayloadTooLargeError(f"Files must be {max_upload_mb} MB or smaller.")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != UPLOAD_PATH:
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(send)
            return

        received = 0
        rejected = False

        async def limited_receive() -> Message:
            nonlocal received, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # Answer here: an exception from receive() would be rewritten as a 400 by FastAPI.
                    rejected = True
                    await self._reject(send)
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            if not rejected:
                await send(message)

        await self.app(scope, limited_receive, guarded_send)

    async def _reject(self, send: Send) -> None:
        body = json.dumps({"detail": self.error.detail, "code": self.error.code}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": self.error.status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
