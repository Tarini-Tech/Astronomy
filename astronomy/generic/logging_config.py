"""Logging for the package: standard error only.

The service runs in a read-only container, so nothing here writes a file or
creates a directory.
"""
import logging


def setup_logging(name=None, log_level=logging.INFO):
    logger = logging.getLogger(name or "astronomy")
    if logger.handlers:
        return logger
    logger.setLevel(log_level)
    handler = logging.StreamHandler()
    handler.setLevel(log_level)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s", datefmt="%H:%M:%S"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger(name=None):
    """Get a logger instance with the package's configuration."""
    return setup_logging(name)
