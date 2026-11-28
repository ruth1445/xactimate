"""Log redaction: no request objects, query strings, e-mail addresses, tokens or cookies in log output."""
import logging
import re

PATTERNS = [
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"), "[token]"),
    (re.compile(r"(?i)\b(sessionid|csrftoken|__Host-sessionid|__Host-csrftoken|CF_Authorization)=[^;\s\"']+"),
     r"\1=[redacted]"),
    (re.compile(r"(?i)\b(password|passwd|secret|authorization|cookie)(\s*[=:]\s*)[^\s,;\"']+"), r"\1\2[redacted]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"(/[^\s\"'?]*)\?[^\s\"']*"), r"\1?[redacted]"),
]


def redact(text):
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactSensitiveFilter(logging.Filter):
    """Drop attached request objects and redact the rendered message."""

    def filter(self, record):
        if getattr(record, "request", None) is not None:
            record.request = None
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - never let logging break a request
            message = str(record.msg)
        record.msg, record.args = redact(message), ()
        return True


class RedactingFormatter(logging.Formatter):
    """Redact the final text, including exception tracebacks."""

    def format(self, record):
        return redact(super().format(record))
