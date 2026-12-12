"""Authenticate and bound inference traffic before request parsing."""
from hmac import compare_digest

from starlette.responses import JSONResponse

from services.core.config import settings


def check_service_configuration():
    if settings.AI_SERVICE_API_KEY and settings.AI_SERVICE_API_KEY == settings.GEMINI_API_KEY:
        raise RuntimeError("Service and provider credentials must differ")
    if not settings.AI_SERVICE_API_KEY and not (
        settings.ENV == "development" and settings.AI_ALLOW_UNAUTHENTICATED
    ):
        raise RuntimeError("AI service authentication is not configured")
    if not 1024 <= settings.MAX_INFERENCE_BODY_BYTES <= 8 * 1024 * 1024:
        raise RuntimeError("Invalid inference body budget")


class InferenceGuard:
    """Only GET/HEAD health and readiness probes bypass the inference guard."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await self.app(scope, receive, send)

        # ASGI mounts retain the full path and extend root_path for the child.
        path = scope["path"]
        root_path = scope.get("root_path", "")
        if root_path and (path == root_path or path.startswith(root_path + "/")):
            path = path[len(root_path):]
        if not path.startswith("/v1/"):
            return await self.app(scope, receive, send)

        async def reject(status, detail, headers=None):
            await JSONResponse({"detail": detail}, status_code=status, headers=headers)(scope, receive, send)

        key = settings.AI_SERVICE_API_KEY
        if key:
            auth = [value for name, value in scope["headers"] if name.lower() == b"authorization"]
            expected = b"Bearer " + key.encode("utf-8")
            if len(auth) != 1 or not compare_digest(auth[0], expected):
                return await reject(401, "Unauthorized", {"WWW-Authenticate": "Bearer"})
        elif not (settings.ENV == "development" and settings.AI_ALLOW_UNAUTHENTICATED):
            return await reject(503, "Service authentication is unavailable")

        limit = settings.MAX_INFERENCE_BODY_BYTES
        if not 1024 <= limit <= 8 * 1024 * 1024:
            return await reject(503, "Service configuration is unavailable")
        lengths = [value for name, value in scope["headers"] if name.lower() == b"content-length"]
        if lengths:
            if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 10:
                return await reject(400, "Invalid Content-Length")
            if int(lengths[0]) > limit:
                return await reject(413, "Request body too large")

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > limit:
                return await reject(413, "Request body too large")
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        consumed = False

        async def replay():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)
