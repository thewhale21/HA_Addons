"""The add-on's options. It has none: everything is set on its web page (src/app_settings.py)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    pass


def load_config() -> Config:
    return Config()
