"""Portable JSON bundles for Presenton templates and their local assets."""

import base64
import hashlib
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

FORMAT = "presenton-template"
VERSION = 1
ASSET_PREFIX = "presenton-template-asset://"
MAX_ASSET_BYTES = 64 * 1024 * 1024
TEMPLATE_FIELDS = (
    "name", "description", "raw_layouts", "components", "merged_components",
    "layouts", "theme", "assets",
)
_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ttf", ".otf", ".woff", ".woff2"}


def _map_strings(value: Any, transform: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return transform(value)
    if isinstance(value, list):
        return [_map_strings(item, transform) for item in value]
    if isinstance(value, dict):
        return {key: _map_strings(item, transform) for key, item in value.items()}
    return value


def _local_asset_url(value: str, local_origins: tuple[str, ...]) -> bool:
    if value.startswith(("/app_data/", "/static/", "/vendor/fonts/")):
        return True
    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        origin = (parsed.scheme.lower(), parsed.netloc.lower())
        allowed = {(urlparse(base).scheme.lower(), urlparse(base).netloc.lower())
                   for base in local_origins if base}
        return origin in allowed and parsed.path.startswith(("/app_data/", "/static/", "/vendor/fonts/"))
    return False


def build_bundle(template: dict[str, Any], resolve: Callable[[str], str | None],
                 local_origins: tuple[str, ...] = ()) -> dict[str, Any]:
    """Embed resolvable app assets once. Other URLs are retained as references."""
    files: dict[str, str] = {}
    references: dict[str, str] = {}
    total = 0

    def embed(value: str) -> str:
        nonlocal total
        if not _local_asset_url(value, local_origins):
            return value
        if value in references:
            return references[value]
        path = resolve(value)
        if not path:
            raise ValueError("A local template asset could not be found")
        source = Path(path)
        if source.stat().st_size > MAX_ASSET_BYTES:
            raise ValueError("Template assets exceed the 64 MB limit")
        data = source.read_bytes()
        extension = source.suffix.lower()
        if extension not in _EXTENSIONS:
            extension = ".bin"
        name = hashlib.sha256(data).hexdigest() + extension
        if name not in files:
            total += len(data)
            if total > MAX_ASSET_BYTES:
                raise ValueError("Template assets exceed the 64 MB limit")
            files[name] = base64.b64encode(data).decode("ascii")
        references[value] = ASSET_PREFIX + name
        return references[value]

    fields = {field: template.get(field) for field in TEMPLATE_FIELDS}
    return {"format": FORMAT, "version": VERSION, "template": _map_strings(fields, embed), "files": files}


def unpack_bundle(bundle: Any, asset_url: Callable[[str], str]) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Validate a bundle and replace embedded references with destination URLs."""
    if not isinstance(bundle, dict) or bundle.get("format") != FORMAT or bundle.get("version") != VERSION:
        raise ValueError("Unsupported template file format or version")
    template, files = bundle.get("template"), bundle.get("files")
    if not isinstance(template, dict) or not isinstance(files, dict):
        raise ValueError("Invalid template file")
    if not isinstance(template.get("name"), str) or not template["name"].strip():
        raise ValueError("Template name is required")
    if not isinstance(template.get("layouts"), dict) or not template["layouts"].get("layouts"):
        raise ValueError("Template layouts are required")

    decoded: dict[str, bytes] = {}
    total = 0
    for name, encoded in files.items():
        if not isinstance(name, str) or not isinstance(encoded, str):
            raise ValueError("Invalid template asset")
        stem, dot, ext = name.partition(".")
        if len(stem) != 64 or any(c not in "0123456789abcdef" for c in stem) or not dot or "." + ext not in _EXTENSIONS | {".bin"}:
            raise ValueError("Invalid template asset name")
        if len(encoded) > 4 * ((MAX_ASSET_BYTES + 2) // 3):
            raise ValueError("Template assets exceed the 64 MB limit")
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            raise ValueError("Invalid template asset encoding") from exc
        total += len(data)
        if total > MAX_ASSET_BYTES or hashlib.sha256(data).hexdigest() != stem:
            raise ValueError("Invalid or oversized template asset")
        decoded[name] = data

    def restore(value: str) -> str:
        if not value.startswith(ASSET_PREFIX):
            return value
        name = value[len(ASSET_PREFIX):]
        if name not in decoded:
            raise ValueError("Template references a missing asset")
        return asset_url(name)

    fields = {field: template.get(field) for field in TEMPLATE_FIELDS}
    return _map_strings(fields, restore), decoded
