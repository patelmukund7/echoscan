"""
EchoScan Edge – Structured Logger
Provides a pre-configured logger instance that every module imports.
Format: timestamp | level | module | message
"""

import logging
import sys


def _build_logger(name: str = "echoscan") -> logging.Logger:
    logger = logging.getLogger(name)

    if logger.handlers:
        # Avoid adding duplicate handlers if module is re-imported
        return logger

    logger.setLevel(logging.DEBUG)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(fmt)
    logger.addHandler(handler)
    logger.propagate = False
    return logger


logger = _build_logger()
