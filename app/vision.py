"""Shared contract and errors for the vision pipeline."""
from __future__ import annotations


class VisionError(RuntimeError):
    """An input frame or model output cannot be processed."""
