"""Shim: this module moved to services.template_presenter.derive."""

import sys
from pathlib import Path

_FASTAPI = str(Path(__file__).resolve().parents[2] / "servers" / "fastapi")
if _FASTAPI not in sys.path:
    sys.path.insert(0, _FASTAPI)

from services.template_presenter.derive import *  # noqa: E402,F401,F403

