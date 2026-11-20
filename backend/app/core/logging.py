"""Logging configuration for Network Auto-Configurator.
Ensures clean, structured logs while guarding against leaking credentials.
"""
import logging
import re
import sys

# Patterns to mask sensitive information in logs
SENSITIVE_PATTERNS = [
    re.compile(r'(password|secret|token|credential|api_key|auth)\s*[=:]\s*["\']?([^"\'\s]+)["\']?', re.IGNORECASE),
]


class MaskingFormatter(logging.Formatter):
    """Custom formatter to sanitize sensitive network credentials from log records."""

    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        for pattern in SENSITIVE_PATTERNS:
            msg = pattern.sub(r'\1=********', msg)
        return msg


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root logger for NAC application."""
    logger = logging.getLogger("nac")
    logger.setLevel(level)
    
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        formatter = MaskingFormatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False
        
    return logger


logger = setup_logging()

