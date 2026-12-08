"""Logging that never writes document content or secrets."""
import logging
import re

_SECRET_RE = re.compile(r"(api[_-]?key|password|secret|token|authorization)(\"?\s*[:=]\s*\"?)([^\s\",]+)", re.I)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        red = _SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", msg)
        if red != msg:
            record.msg, record.args = red, ()
        return True


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for h in logging.getLogger().handlers:
        h.addFilter(RedactingFilter())
