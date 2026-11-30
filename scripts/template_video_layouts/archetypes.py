"""Shim: this module moved to services.template_presenter.archetypes."""

import sys
from pathlib import Path

_FASTAPI = str(Path(__file__).resolve().parents[2] / "servers" / "fastapi")
if _FASTAPI not in sys.path:
    sys.path.insert(0, _FASTAPI)

from services.template_presenter.archetypes import *  # noqa: E402,F401,F403
from services.template_presenter.archetypes import _component, _rect  # noqa: E402,F401
