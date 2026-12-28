"""Logging configuration for the application."""

from __future__ import annotations

import logging
import sys

from .config import get_settings


def setup_logging(level: str | None = None, log_file: str | None = None) -> None:
    """Configure root logger to stdout (and optionally a file)."""
    settings = get_settings()
    lvl = (level or settings.log_level).upper()
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    file_b = log_file if log_file is not None else settings.log_file
    if file_b:
        handlers.append(logging.FileHandler(file_b, encoding="utf-8"))

    logging.basicConfig(
        level=getattr(logging, lvl, logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        handlers=handlers,
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
