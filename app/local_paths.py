"""Paths for current-user local application files."""

import os
from pathlib import Path


def local_app_directory() -> Path:
    local_app_data = os.getenv("LOCALAPPDATA")
    if not local_app_data:
        raise RuntimeError("Windows local application data directory is missing.")
    return Path(local_app_data) / "EmailOps"
