"""Shared helpers for the unittest suite (no network, temp directories)."""
from __future__ import annotations

import os
from pathlib import Path

from internship_agent.config import Config, load_config

_ENV_KEYS = ("INTERN_AGENT_DATA_DIR", "INTERN_AGENT_DOCS_DIR", "INTERN_AGENT_HOME")


def make_config(tmpdir: str | Path, toml_text: str = "") -> Config:
    """Create an isolated config rooted at *tmpdir*."""
    base = Path(tmpdir)
    base.mkdir(parents=True, exist_ok=True)
    (base / "config.toml").write_text(toml_text, encoding="utf-8")
    saved = {k: os.environ.pop(k, None) for k in _ENV_KEYS}
    try:
        return load_config(base_dir=base)
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value
