# logging_config.py (in your project root)
import os
import logging
import logging.handlers
from pathlib import Path


def setup_logging(name=None, log_level=logging.INFO):
    """
    Set up centralized logging for the entire application

    Args:
        name: Logger name (usually __name__)
        log_level: Logging level

    Returns:
        Logger instance
    """
    # Get project root directory (where this file is located)
    PROJECT_ROOT = Path(__file__).parent.absolute()

    # Create logs directory in project root
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)

    # Configure logger
    logger = logging.getLogger(name or "muhurat_app")

    # Avoid duplicate handlers if logger already configured
    if logger.handlers:
        return logger

    logger.setLevel(log_level)

    # Create formatters
    detailed_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    simple_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )

    # File handler - all logs go to main logs folder
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "muhurat_app.log",
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(detailed_formatter)

    # Console handler - only important logs
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(simple_formatter)

    # Add handlers to logger
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def get_logger(name=None):
    """Get a logger instance with centralized configuration"""
    return setup_logging(name)