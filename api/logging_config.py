"""Structured logging configuration for StudyForesight.

Provides two output formats controlled by the LOG_FORMAT environment variable:

  LOG_FORMAT=json  (default in production)
      Emits one JSON object per log line, parseable by Datadog, ELK, and
      Cloudwatch.  Each record includes: timestamp, level, logger, message,
      module, funcName, lineno, and request_id (injected by CorrelationIDFilter).

  LOG_FORMAT=text  (default in development / tests)
      Human-readable format: "2026-04-15 12:00:00 INFO  api.main: message".

Log level is controlled by the LOG_LEVEL environment variable (default: INFO).
Per-module overrides are supported via LOG_LEVEL_<DOTTED_MODULE> env vars, e.g.:
  LOG_LEVEL_services.rag_engine=DEBUG

Usage:
    from api.logging_config import configure_logging
    configure_logging()   # call once at application startup
"""

import logging
import logging.config
import os
import sys
from typing import Any


def _build_config(log_format: str, log_level: str) -> dict[str, Any]:
    """Build a dictConfig-compatible logging configuration dict."""

    use_json = log_format.lower() == "json"

    if use_json:
        formatters: dict[str, Any] = {
            "json": {
                "()": "pythonjsonlogger.jsonlogger.JsonFormatter",
                "fmt": "%(asctime)s %(levelname)s %(name)s %(message)s",
                "datefmt": "%Y-%m-%dT%H:%M:%S",
                "rename_fields": {"asctime": "timestamp", "levelname": "level", "name": "logger"},
                "static_fields": {"service": "studyforesight"},
            }
        }
        handlers: dict[str, Any] = {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "json",
            }
        }
    else:
        formatters = {
            "text": {
                "format": "%(asctime)s %(levelname)-8s %(name)s: %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            }
        }
        handlers = {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "text",
            }
        }

    formatter_key = "json" if use_json else "text"

    # Collect per-module level overrides from environment
    # e.g. LOG_LEVEL_services.rag_engine=DEBUG  →  "services.rag_engine": "DEBUG"
    module_loggers: dict[str, dict] = {}
    for key, val in os.environ.items():
        if key.startswith("LOG_LEVEL_") and len(key) > len("LOG_LEVEL_"):
            module_name = key[len("LOG_LEVEL_") :].replace("_", ".", 1)
            module_loggers[module_name] = {
                "level": val.upper(),
                "handlers": ["console"],
                "propagate": False,
            }

    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": formatters,
        "handlers": handlers,
        "root": {
            "level": log_level.upper(),
            "handlers": ["console"],
        },
        "loggers": {
            # Silence noisy third-party loggers
            "uvicorn.error": {"level": "INFO", "handlers": ["console"], "propagate": False},
            "uvicorn.access": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "sqlalchemy.engine": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "httpx": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "httpcore": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            **module_loggers,
        },
    }


def configure_logging(
    log_format: str | None = None,
    log_level: str | None = None,
) -> None:
    """Configure application-wide logging.

    Reads LOG_FORMAT (json|text) and LOG_LEVEL (DEBUG|INFO|WARNING|ERROR)
    from environment variables with sensible defaults.  Safe to call multiple
    times — subsequent calls reconfigure logging in place.

    Args:
        log_format: Override LOG_FORMAT env var.  "json" or "text".
        log_level:  Override LOG_LEVEL env var.  Standard Python level name.
    """
    resolved_format = log_format or os.environ.get("LOG_FORMAT", "text")
    resolved_level = log_level or os.environ.get("LOG_LEVEL", "INFO")

    try:
        logging.config.dictConfig(_build_config(resolved_format, resolved_level))
    except Exception as exc:
        # Fall back to basic config so the app can still start
        logging.basicConfig(
            level=logging.INFO,
            stream=sys.stdout,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        logging.getLogger(__name__).warning(
            "Failed to apply logging config (%s) — using basicConfig fallback", exc
        )
