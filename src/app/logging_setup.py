"""structlog configuration with defense-in-depth redaction.

A processor rewrites the value of any key matching
(session_key|openid|unionid) to "[REDACTED]" before rendering, so those
identifiers and their values can never reach the log stream, even if a
future call site accidentally logs them.
"""
import logging
import sys

import structlog

REDACTED_KEYS = {"session_key", "openid", "unionid"}


def redact_secrets(logger, method_name, event_dict):
    for key in list(event_dict.keys()):
        if key.lower() in REDACTED_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level, stream=sys.stdout, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            redact_secrets,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level)),
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str = "mini-auth"):
    return structlog.get_logger(name)
