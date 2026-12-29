"""The application log: one line per failed or slow request, and every unexpected error.

It must not hold client data. So it writes the route, never the real address with its ids and search
words, and nothing that was sent. It goes to the standard error output, where the server or its
service manager keeps it.
"""
import logging
import time

from app.core.config import settings

logger = logging.getLogger("app.requests")


def set_up_logging() -> None:
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:  # the module can be imported twice, for example by the tests
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)


class RequestLog:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        started, status = time.monotonic(), 500

        async def note_status(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, note_status)
        finally:
            seconds = time.monotonic() - started
            # The pattern, like /api/cases/{case_id}. Nothing matched: the path is the sender's own text.
            route = getattr(scope.get("route"), "path", None) or "(no route)"
            line = (scope["method"], route, status, seconds)
            if status >= 500:
                logger.error("%s %s -> %s in %.2f s", *line)
            elif seconds > settings.slow_request_seconds:
                logger.warning("slow: %s %s -> %s in %.2f s", *line)
            elif status in (403, 413, 429):
                logger.warning("refused: %s %s -> %s in %.2f s", *line)
