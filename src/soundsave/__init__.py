"""Soundsave — keep a local music archive in sync and upgrade its quality."""

import re
from pathlib import Path

_PYPROJECT = Path(__file__).resolve().parents[2] / 'pyproject.toml'


def _read_version() -> str:
    """Read the version from pyproject.toml: the only place a release changes it."""
    try:
        text = _PYPROJECT.read_text(encoding='utf-8')
    except OSError:
        return '0.0.0'
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else '0.0.0'


__version__ = _read_version()

__all__ = ['__version__']
