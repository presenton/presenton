import asyncio
import base64
import contextlib
import html
import logging
import mimetypes
import os
import re
import urllib.parse
import tempfile
import uuid
import shutil
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import lxml.etree as lxml_etree
from fastapi import HTTPException, UploadFile
from pydantic import BaseModel

from api.v1.auth.assets import (
    SHARED_APP_DATA_ROOTS,
    is_public_font_asset,
    normalized_app_data_parts,
)
from services.export_task_service import EXPORT_TASK_SERVICE
from templates.pptx_font_utils import (
    FontDetail,
    _font_style_variant,
    extract_used_font_variants_from_pptx,
    extract_used_fonts_from_pptx,
    get_available_and_unavailable_fonts_for_pptx,
    convert_eot_to_ttf,
    extract_font_name_from_file,
    extract_raw_fonts_and_embedded_details,
    get_font_details,
    get_static_font_url,
    get_index_of_matching_font_detail_or_none,
    normalize_font_family_name,
    normalize_font_variants,
    replace_fonts_in_pptx,
    resolve_font_asset_url,
)
from utils.asset_directory_utils import (
    absolute_fastapi_asset_url,
    get_uploads_directory,
    resolve_app_path_to_filesystem,
)
from utils.export_permissions import finalize_export_permissions
from utils.get_env import (
    get_app_data_directory_env,
    get_fastapi_internal_url_env,
)
from utils.font_uploads import (
    download_font_uploads,
    get_font_upload_url,
    get_font_uploads_for_names_by_variant,
    persist_font_file,
    read_upload_with_size_limit,
    safe_font_filename,
)


class FontInfo(BaseModel):
    name: str
    url: str | None = None
    original_name: str | None = None
    family_name: str | None = None
    variant: str | None = None
    variants: List[str] | None = None


class FontCheckResponse(BaseModel):
    available_fonts: List[FontInfo]
    unavailable_fonts: List[FontInfo]


FontInfoData = Tuple[str, Optional[str]] | Tuple[str, Optional[str], List[str]]


class FontsUploadAndSlidesPreviewResponse(BaseModel):
    slide_image_urls: List[str]
    pptx_url: str
    modified_pptx_url: str
    fonts: dict


def _selected_google_font_maps(
    google_font_original_names: Optional[List[str]],
    google_font_replacement_names: Optional[List[str]],
    google_font_names: Optional[List[str]],
    google_font_urls: Optional[List[str]],
) -> Tuple[Dict[str, str], Dict[str, str]]:
    replacement_names = google_font_replacement_names or google_font_names
    num_original_names = len(google_font_original_names or [])
    num_replacement_names = len(replacement_names or [])
    num_urls = len(google_font_urls or [])

    if (num_replacement_names and not num_urls) or (
        num_urls and not num_replacement_names
    ):
        raise HTTPException(
            status_code=400,
            detail="Both Google font replacement names and URLs must be provided together",
        )
    if num_replacement_names != num_urls:
        raise HTTPException(
            status_code=400,
            detail="Number of Google font replacement names must match number of Google font URLs",
        )
    if num_original_names and num_original_names != num_replacement_names:
        raise HTTPException(
            status_code=400,
            detail="Number of Google font original names must match number of Google font replacements",
        )

    selected_fonts: Dict[str, str] = {}
    replacements: Dict[str, str] = {}
    if google_font_original_names:
        for original_name, replacement_name, url in zip(
            google_font_original_names,
            replacement_names or [],
            google_font_urls or [],
        ):
            original_name = original_name.strip()
            replacement_name = replacement_name.strip()
            url = url.strip()
            if not original_name or not replacement_name or not url:
                continue
            selected_fonts[replacement_name] = url
            replacements[original_name] = replacement_name
        return selected_fonts, replacements

    for replacement_name, url in zip(replacement_names or [], google_font_urls or []):
        replacement_name = replacement_name.strip()
        url = url.strip()
        if replacement_name and url:
            selected_fonts[replacement_name] = url
    return selected_fonts, replacements


class _PreviewLogger:
    def info(self, message: str):
        print(f"[fonts-preview] {message}")

    def warning(self, message: str):
        print(f"[fonts-preview] WARNING: {message}")

    def error(self, message: str):
        print(f"[fonts-preview] ERROR: {message}")


LOGGER = logging.getLogger(__name__)

PREVIEW_WIDTH = 1280
PREVIEW_HEIGHT = 720
EMU_PER_PIXEL = 9525
TAILWIND_BROWSER_SCRIPT_PATH = "/static/vendor/tailwindcss-browser-4.3.3.js"
CHART_JS_SCRIPT_PATH = "/static/vendor/chart-4.5.1.umd.min.js"
CHART_DATALABELS_SCRIPT_PATH = (
    "/static/vendor/chartjs-plugin-datalabels-2.2.0.min.js"
)
MAX_TEMPLATE_PREVIEW_SLIDES = 50
MAX_FONT_CHECK_UPLOAD_SIZE_BYTES = 100 * 1024 * 1024
FONT_CHECK_UPLOAD_SIZE_ERROR = "File size must be less than 100MB."
INVALID_PPTX_UPLOAD_ERROR = (
    "The uploaded PowerPoint file is corrupted or unsupported."
)
# The export runtime rewrites non-HTTP @font-face sources into base64 data URIs
# and repeats the font CSS in every slide document. A large CJK font library
# therefore turns a two dozen slide deck into gigabytes of HTML and exhausts the
# Node heap, so app-data fonts are served over HTTP and every remaining inline
# font is capped at this size.
PREVIEW_INLINE_FONT_MAX_BYTES = 1024 * 1024
PREVIEW_DEFAULT_FASTAPI_INTERNAL_URL = "http://127.0.0.1:8000"
# (normalized family, weight or None for any weight, style)
FontFaceKey = Tuple[str, Optional[int], str]

PPT_NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_DECLARATION_PATTERN = re.compile(rb"^\s*<\?xml[^>]*\?>\s*")

ET.register_namespace("p", PPT_NS["p"])
ET.register_namespace("r", PPT_NS["r"])


def _preview_dimensions_from_document(width: float, height: float) -> Tuple[int, int]:
    try:
        source_width = float(width)
        source_height = float(height)
    except (TypeError, ValueError):
        return PREVIEW_WIDTH, PREVIEW_HEIGHT

    if source_width <= 0 or source_height <= 0:
        return PREVIEW_WIDTH, PREVIEW_HEIGHT

    # export-core normalizes PPTX-to-JSON coordinates to a 1280px-wide canvas.
    # Capture previews in that same coordinate space so decks whose native PPTX
    # dimensions are larger (for example 1707x960) do not render as a smaller
    # 1280x720 slide in the top-left of a larger image.
    normalized_height = int(round(source_height * PREVIEW_WIDTH / source_width))
    return PREVIEW_WIDTH, max(1, normalized_height)


def _preview_dimensions_from_pptx(pptx_path: str) -> Tuple[int, int]:
    """Derive export-core's normalized canvas from the PPTX aspect ratio."""
    try:
        with zipfile.ZipFile(pptx_path, "r") as archive:
            presentation_xml = archive.read("ppt/presentation.xml")
        root = ET.fromstring(presentation_xml)
        slide_size = root.find("p:sldSz", PPT_NS)
        if slide_size is None:
            return PREVIEW_WIDTH, PREVIEW_HEIGHT
        return _preview_dimensions_from_document(
            int(slide_size.attrib["cx"]) / EMU_PER_PIXEL,
            int(slide_size.attrib["cy"]) / EMU_PER_PIXEL,
        )
    except (KeyError, OSError, ValueError, zipfile.BadZipFile, ET.ParseError):
        return PREVIEW_WIDTH, PREVIEW_HEIGHT


def _css_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _font_weight_for_css(font_detail: FontDetail, variant: str) -> int:
    if font_detail.weight_class is not None:
        return int(font_detail.weight_class)
    if "bold" in variant:
        return 700
    return 400


def _font_style_for_css(variant: str) -> str:
    if "italic" in variant:
        return "italic"
    return "normal"


def _preview_warning(logger, message: str) -> None:
    """Report a preview problem through the request logger and the server log."""
    LOGGER.warning(message)
    if logger is not None and logger is not LOGGER:
        logger.warning(message)


def _preview_fastapi_internal_base_url() -> str:
    configured = (get_fastapi_internal_url_env() or "").strip().rstrip("/")
    return configured or PREVIEW_DEFAULT_FASTAPI_INTERNAL_URL


def _preview_app_data_http_url(relative_path: str) -> str:
    quoted = urllib.parse.quote(relative_path.lstrip("/"), safe="/")
    return f"{_preview_fastapi_internal_base_url()}/app_data/{quoted}"


def _preview_app_data_font_relative_path(relative_path: str) -> Optional[str]:
    """Return a safe preview-font path under APP_DATA_DIRECTORY, else None."""
    normalized = (relative_path or "").strip("/")
    if not normalized or "\x00" in normalized or "\\" in normalized:
        return None
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts) or not is_public_font_asset(
        tuple(parts)
    ):
        return None
    return normalized


def _preview_shared_font_relative_path(
    font_path: str, app_data_directory: str
) -> Optional[str]:
    """Map a local font to its public path, resolving symlinked asset roots."""
    app_data_abs = os.path.abspath(app_data_directory)
    try:
        resolved_font = os.path.realpath(font_path)
        lexical_relative = os.path.relpath(
            os.path.abspath(font_path), app_data_abs
        ).replace(os.sep, "/")
    except (OSError, ValueError):
        return None

    candidates: List[Tuple[str, str]] = []
    for root in sorted(SHARED_APP_DATA_ROOTS):
        try:
            resolved_root = os.path.realpath(os.path.join(app_data_abs, root))
            if (
                os.path.commonpath(
                    [os.path.normcase(resolved_font), os.path.normcase(resolved_root)]
                )
                != os.path.normcase(resolved_root)
            ):
                continue
            relative = os.path.relpath(resolved_font, resolved_root).replace(
                os.sep, "/"
            )
        except (OSError, ValueError):
            continue
        if relative in (".", "..") or relative.startswith("../"):
            continue
        candidates.append((root, f"{root}/{relative}"))

    for root, candidate in candidates:
        if lexical_relative == root or lexical_relative.startswith(f"{root}/"):
            return _preview_app_data_font_relative_path(candidate)
    if len(candidates) == 1:
        return _preview_app_data_font_relative_path(candidates[0][1])
    return None


def _preview_http_url_for_app_data_file(font_path: str) -> Optional[str]:
    """HTTP URL for a preview font under APP_DATA_DIRECTORY, else None.

    Only the shared font roots (``fonts`` and ``templates``) are eligible;
    owner-scoped app-data directories stay on the regular inline path.
    """
    if not font_path:
        return None

    app_data_directory = get_app_data_directory_env()
    if not app_data_directory:
        return None

    relative_path = _preview_shared_font_relative_path(
        font_path, app_data_directory
    )
    if not relative_path:
        return None
    return _preview_app_data_http_url(relative_path)


def _preview_http_url_for_app_data_url(url: str) -> Optional[str]:
    """HTTP URL for a font URL served from /app_data, else None.

    Absolute ``http(s)://<origin>/app_data/...`` URLs (what
    ``absolute_fastapi_asset_url`` returns when NEXT_PUBLIC_FAST_API is set) and
    ``file:`` URLs under APP_DATA_DIRECTORY are remapped to the loopback origin
    so Chromium can fetch them instead of base64 encoding the font per slide.
    Only fonts under the shared ``fonts`` and ``templates`` roots are eligible;
    owner-scoped app-data paths are left alone.

    Remote and inline font URLs (``fonts.googleapis.com``, ``data:``, ``blob:``)
    are left untouched: they are already fetchable by the export runtime, so
    they stay outside the inline size cap. That is a known limitation, not an
    oversight.
    """
    if not url:
        return None

    parsed = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(parsed.path)
    if parsed.scheme == "file":
        return _preview_http_url_for_app_data_file(path)
    if parsed.scheme in ("http", "https"):
        parts = normalized_app_data_parts(url)
        if not parts or not is_public_font_asset(parts):
            return None
        return _preview_app_data_http_url("/".join(parts))
    if parsed.scheme:
        return None
    if path.startswith("/app_data/"):
        parts = normalized_app_data_parts(url)
        if not parts or not is_public_font_asset(parts):
            return None
        return _preview_app_data_http_url("/".join(parts))
    if os.path.isabs(url):
        return _preview_http_url_for_app_data_file(url)
    return None


def _preview_font_size_bytes(font_path: str) -> int:
    try:
        return os.path.getsize(font_path)
    except OSError:
        return 0


def _preview_warn_skipped_inline_font(
    logger, font_label: str, size_bytes: int
) -> None:
    _preview_warning(
        logger,
        "Skipping inline preview font "
        f"{font_label}: {size_bytes} bytes exceeds the "
        f"{PREVIEW_INLINE_FONT_MAX_BYTES} byte inline limit and no HTTP URL "
        "is available for it",
    )


def _preview_font_url_for_inline(font_path: str, logger=None) -> Optional[str]:
    """Font source URL safe to inline, or None when it must be skipped."""
    http_url = _preview_http_url_for_app_data_file(font_path)
    if http_url:
        return http_url

    size_bytes = _preview_font_size_bytes(font_path)
    if size_bytes > PREVIEW_INLINE_FONT_MAX_BYTES:
        _preview_warn_skipped_inline_font(
            logger, repr(os.path.basename(font_path)), size_bytes
        )
        return None

    return Path(font_path).resolve().as_uri()


def _preview_url_font_details(url: str) -> Optional[FontDetail]:
    """Best-effort metadata for a font URL, without blocking URL-served CSS."""
    resolved = resolve_app_path_to_filesystem(url)
    if not resolved:
        return None
    try:
        detail = get_font_details(resolved)
    except (OSError, ValueError):
        return None
    return None if detail.error else detail


_PREVIEW_FONT_WEIGHT_SUFFIXES = (
    (r"(?:extra|ultra|super)[\s_-]*black|extra[\s_-]*heavy", 950),
    (r"(?:extra|ultra)[\s_-]*bold", 800),
    (r"(?:semi|demi)[\s_-]*bold|demi", 600),
    (r"(?:extra|ultra)[\s_-]*light", 200),
    (r"(?:extra|ultra)[\s_-]*thin|thin|hairline", 100),
    (r"black|heavy", 900),
    (r"bold", 700),
    (r"medium", 500),
    (r"light", 300),
    (r"regular|normal|book", 400),
)


def _preview_split_font_variant_name(
    font_name: str,
) -> Tuple[str, Optional[int], str, str]:
    """Mirror export-core's font family suffix parsing for inline fonts."""
    name = (font_name or "").strip()
    italic = False
    italic_match = re.match(
        r"^(.+?)[\s_-]*(?:italic|oblique)$", name, re.IGNORECASE
    )
    if italic_match and italic_match.group(1).strip():
        name = re.sub(r"[\s_-]+$", "", italic_match.group(1))
        italic = True
    upright = name
    weight: Optional[int] = None
    for pattern, value in _PREVIEW_FONT_WEIGHT_SUFFIXES:
        weight_match = re.match(
            rf"^(.+?)[\s_-]+(?:{pattern})$", name, re.IGNORECASE
        )
        if weight_match and weight_match.group(1).strip():
            name = weight_match.group(1)
            weight = value
            break
    return name.strip(), weight, "italic" if italic else "normal", upright


def _preview_inline_font_face_coverage(family: str) -> Set[FontFaceKey]:
    """Faces export-core declares for an inline ``family -> data URI`` entry."""
    full_name = (family or "").strip()
    if not full_name:
        return set()
    base, weight, style, upright = _preview_split_font_variant_name(full_name)
    if weight is None and style == "normal":
        return {(_normalized_css_font_family(full_name), 400, style)}
    covered: Set[FontFaceKey] = {
        (_normalized_css_font_family(full_name), None, style),
        (
            _normalized_css_font_family(base),
            weight if weight is not None else 400,
            style,
        ),
    }
    if style == "italic" and weight is not None and upright != base:
        covered.add((_normalized_css_font_family(upright), None, style))
    return covered


def _is_font_face_covered(
    family: str,
    weight: int,
    style: str,
    covered: Set[FontFaceKey],
) -> bool:
    normalized = _normalized_css_font_family(family)
    return (normalized, weight, style) in covered or (
        normalized,
        None,
        style,
    ) in covered


def _font_face_css_for_url_fonts(
    preview_fonts: Optional[Dict[str, str]],
) -> Tuple[str, Set[FontFaceKey]]:
    """CSS for fonts served over HTTP plus the faces it covers."""
    rules: List[str] = []
    covered_font_faces: Set[FontFaceKey] = set()
    seen: Set[Tuple[str, str]] = set()

    for family, url in (preview_fonts or {}).items():
        family = (family or "").strip()
        url = (url or "").strip()
        if not family or not url:
            continue

        http_url = _preview_http_url_for_app_data_url(url)
        if not http_url:
            continue

        font_detail = _preview_url_font_details(url)
        if font_detail is not None:
            variant = _font_detail_variant(font_detail, os.path.basename(http_url))
            family_names = {
                family,
                font_detail.family_name,
                font_detail.full_name,
                font_detail.postscript_name,
                _actual_uploaded_font_name(font_detail, variant, http_url),
            }
            font_weight = _font_weight_for_css(font_detail, variant)
            font_style = _font_style_for_css(variant)
        else:
            variant = _font_style_variant(family, None, [])
            family_names = {family}
            font_weight = 700 if "bold" in variant else 400
            font_style = _font_style_for_css(variant)

        for family_name in sorted(name for name in family_names if name):
            key = (family_name, http_url)
            if key in seen:
                continue
            seen.add(key)
            covered_font_faces.add(
                (_normalized_css_font_family(family_name), font_weight, font_style)
            )
            rules.append(
                "@font-face { "
                f'font-family: "{_css_string(family_name)}"; '
                f'src: url("{_css_url_value(http_url)}"); '
                f"font-weight: {font_weight}; "
                f"font-style: {font_style}; "
                "font-display: block; "
                "}"
            )

    return "\n".join(rules), covered_font_faces


def _preview_font_css_and_inline_fonts(
    preview_fonts: Optional[Dict[str, str]],
    logger=None,
) -> Tuple[str, Set[FontFaceKey], Dict[str, str]]:
    """Split preview fonts into URL-served CSS and small inline data URIs.

    Returns ``(css, covered_font_faces, inline_fonts)``. Only fonts that cannot
    be served over HTTP and stay under ``PREVIEW_INLINE_FONT_MAX_BYTES`` remain
    in ``inline_fonts``; anything larger is skipped with a warning instead of
    being base64 encoded into every slide document.
    """
    url_css, covered_font_faces = _font_face_css_for_url_fonts(preview_fonts)
    inline_fonts: Dict[str, str] = {}

    for family, url in (preview_fonts or {}).items():
        family = (family or "").strip()
        url = (url or "").strip()
        if not family or not url:
            continue
        if _preview_http_url_for_app_data_url(url):
            # Already declared by the URL-served CSS above.
            continue

        resolved_font = resolve_app_path_to_filesystem(url)
        if not resolved_font:
            candidate = urllib.parse.unquote(urllib.parse.urlparse(url).path)
            if os.path.isabs(candidate) and os.path.isfile(candidate):
                resolved_font = candidate
        if resolved_font:
            size_bytes = _preview_font_size_bytes(resolved_font)
            if size_bytes > PREVIEW_INLINE_FONT_MAX_BYTES:
                _preview_warn_skipped_inline_font(logger, repr(family), size_bytes)
                continue

        inline_fonts[family] = url
        covered_font_faces.update(_preview_inline_font_face_coverage(family))

    return url_css, covered_font_faces, inline_fonts


def _font_face_css_for_local_fonts(
    font_paths: List[str],
    covered_font_faces: Optional[Set[FontFaceKey]] = None,
    logger=None,
) -> str:
    rules: List[str] = []
    seen: Set[Tuple[str, str]] = set()
    covered = covered_font_faces or set()
    for font_path in font_paths:
        if not os.path.isfile(font_path):
            continue

        font_detail = get_font_details(font_path)
        if font_detail.error:
            continue

        variant = _font_detail_variant(font_detail, os.path.basename(font_path))
        if variant == "unsupported":
            variant = "regular"

        font_weight = _font_weight_for_css(font_detail, variant)
        font_style = _font_style_for_css(variant)
        family_names = {
            name
            for name in (
                font_detail.family_name,
                font_detail.full_name,
                font_detail.postscript_name,
                _actual_uploaded_font_name(font_detail, variant, font_path),
            )
            if name
            and not _is_font_face_covered(name, font_weight, font_style, covered)
        }
        if not family_names:
            continue

        font_url = _preview_font_url_for_inline(font_path, logger)
        if not font_url:
            continue

        for family_name in sorted(family_names):
            key = (family_name, font_url)
            if key in seen:
                continue
            seen.add(key)
            rules.append(
                '@font-face { '
                f'font-family: "{_css_string(family_name)}"; '
                f'src: url("{font_url}"); '
                f"font-weight: {font_weight}; "
                f"font-style: {font_style}; "
                "font-display: block; "
                "}"
            )

    return "\n".join(rules)


def _preview_asset_url_to_data_uri(
    url: str,
    relative_asset_root: Optional[str] = None,
    trusted_local_files: Optional[Set[str]] = None,
) -> str:
    if not url:
        return url

    parsed = urllib.parse.urlparse(url)
    fallback_url = url
    if parsed.scheme in ("http", "https"):
        if not parsed.path.startswith(
            ("/app_data/", "/static/", "/vendor/fonts/")
        ):
            return url
        candidate = urllib.parse.unquote(parsed.path)
    elif parsed.scheme == "file":
        candidate = urllib.parse.unquote(parsed.path)
    elif url.startswith(("/app_data/", "/static/", "/vendor/fonts/")):
        candidate = url
        if not url.startswith("/vendor/fonts/"):
            fallback_url = absolute_fastapi_asset_url(candidate)
    elif (
        not parsed.scheme
        and relative_asset_root
        and parsed.path
        and not url.startswith(("/", "//"))
    ):
        asset_root = os.path.realpath(relative_asset_root)
        candidate = os.path.realpath(
            os.path.join(asset_root, urllib.parse.unquote(parsed.path))
        )
        try:
            if os.path.commonpath([candidate, asset_root]) != asset_root:
                return url
        except ValueError:
            return url
    else:
        return url

    resolved = None
    if trusted_local_files and os.path.isabs(candidate):
        trusted_candidate = os.path.realpath(candidate)
        if trusted_candidate in trusted_local_files and os.path.isfile(
            trusted_candidate
        ):
            resolved = trusted_candidate
    if not resolved:
        resolved = resolve_app_path_to_filesystem(candidate)
    if not resolved:
        return fallback_url

    try:
        data = Path(resolved).read_bytes()
    except OSError:
        return fallback_url

    leading_data = data.lstrip()[:512].lower()
    if leading_data.startswith(b"<svg") or (
        leading_data.startswith(b"<?xml") and b"<svg" in leading_data
    ):
        mime_type = "image/svg+xml"
    else:
        # Windows registry MIME associations can identify bundled fonts as
        # application/octet-stream. Keep embedded font types deterministic.
        font_mime_types = {
            ".ttf": "font/ttf",
            ".otf": "font/otf",
            ".woff": "font/woff",
            ".woff2": "font/woff2",
        }
        mime_type = (
            font_mime_types.get(Path(resolved).suffix.lower())
            or mimetypes.guess_type(resolved)[0]
            or "application/octet-stream"
        )
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _localize_preview_asset_urls(
    html: str,
    relative_asset_root: Optional[str] = None,
    trusted_local_files: Optional[Set[str]] = None,
) -> str:
    def replace_attr(match: re.Match[str]) -> str:
        localized_url = _preview_asset_url_to_data_uri(
            match.group("url"),
            relative_asset_root,
            trusted_local_files,
        )
        return (
            f"{match.group('prefix')}"
            f"{localized_url}"
            f"{match.group('suffix')}"
        )

    def replace_css_url(match: re.Match[str]) -> str:
        quote = match.group("quote") or ""
        localized_url = _preview_asset_url_to_data_uri(
            match.group("url"),
            relative_asset_root,
            trusted_local_files,
        )
        return (
            f"url({quote}"
            f"{localized_url}"
            f"{quote})"
        )

    html = re.sub(
        r"(?P<prefix>\b(?:src|href|xlink:href)=['\"])(?P<url>[^'\"]+)(?P<suffix>['\"])",
        replace_attr,
        html,
        flags=re.IGNORECASE,
    )
    return re.sub(
        r"url\((?P<quote>['\"]?)(?P<url>[^)'\"]+)(?P=quote)\)",
        replace_css_url,
        html,
        flags=re.IGNORECASE,
    )


def _normalized_css_font_family(value: str) -> str:
    return " ".join(value.replace("_", " ").split()).casefold()


def _font_stylesheet_links_for_slide_html(
    slide_html: str, declared_font_css: str = ""
) -> str:
    declared_font_names = {
        _normalized_css_font_family(font_name)
        for font_name in re.findall(
            r"font-family\s*:\s*['\"]?([^;'\"}]+)",
            declared_font_css,
            flags=re.IGNORECASE,
        )
        if font_name.strip()
    }
    font_names = sorted(
        {
            font_name.replace("_", " ").strip()
            for font_name in re.findall(r"font-\[\s*['\"]([^'\"]+)['\"]\s*\]", slide_html)
            if font_name.strip()
            and _normalized_css_font_family(font_name) not in declared_font_names
        }
    )
    rules: List[str] = []
    for font_name in font_names:
        font_url = resolve_font_asset_url(font_name)
        if not font_url:
            continue
        rules.append(
            '<style>@font-face{'
            f'font-family:"{html.escape(font_name, quote=True)}";'
            f'src:url("{html.escape(font_url, quote=True)}");'
            'font-display:swap}</style>'
        )
    return "\n".join(rules)


def _is_font_stylesheet_url(url: str) -> bool:
    return bool(re.search(r"\.css(?:\?|$)", url, flags=re.IGNORECASE))


def _font_stylesheet_links_for_urls(urls: List[str]) -> str:
    links: List[str] = []
    seen: Set[str] = set()
    for url in urls:
        if not url or url in seen or not _is_font_stylesheet_url(url):
            continue
        seen.add(url)
        links.append(
            f'<link href="{html.escape(url, quote=True)}" rel="stylesheet">'
        )
    return "\n".join(links)


def _font_css_family_aliases(font_css: str) -> str:
    if not font_css:
        return ""

    aliases: List[str] = []
    seen: Set[str] = set()
    font_face_blocks = re.findall(
        r"@font-face\s*{[^{}]*}",
        font_css,
        flags=re.IGNORECASE | re.DOTALL,
    )
    for block in font_face_blocks:
        family_match = re.search(
            r"font-family\s*:\s*['\"]?([^;'\"}]+)['\"]?",
            block,
            flags=re.IGNORECASE,
        )
        if not family_match:
            continue

        family_name = family_match.group(1).strip()
        alias_name = " ".join(family_name.replace("_", " ").split())
        if not alias_name or alias_name == family_name:
            continue

        alias_block = re.sub(
            r"(font-family\s*:\s*)['\"]?[^;'\"}]+['\"]?",
            lambda match: f'{match.group(1)}"{_css_string(alias_name)}"',
            block,
            count=1,
            flags=re.IGNORECASE,
        )
        if alias_block in seen:
            continue
        seen.add(alias_block)
        aliases.append(alias_block)

    return "\n".join(aliases)


def _css_attribute_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _css_url_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "")


def _font_face_css_for_declared_fonts(font_css: str) -> str:
    if not font_css:
        return ""

    rules: List[str] = []
    seen: Set[Tuple[str, str, int, str]] = set()
    font_face_blocks = re.findall(
        r"@font-face\s*{[^{}]*}",
        font_css,
        flags=re.IGNORECASE | re.DOTALL,
    )
    for block in font_face_blocks:
        family_match = re.search(
            r"font-family\s*:\s*['\"]?([^;'\"}]+)['\"]?",
            block,
            flags=re.IGNORECASE,
        )
        src_match = re.search(
            r"url\(\s*['\"]?([^)'\"\s]+)['\"]?\s*\)",
            block,
            flags=re.IGNORECASE,
        )
        if not family_match or not src_match:
            continue

        declared_family = family_match.group(1).strip()
        source_url = src_match.group(1).strip()
        resolved_path = resolve_app_path_to_filesystem(source_url)
        if not declared_family or not resolved_path:
            continue

        font_detail = get_font_details(resolved_path)
        if font_detail.error:
            continue

        variant = _font_detail_variant(font_detail, os.path.basename(resolved_path))
        if variant == "unsupported":
            variant = "regular"
        font_weight = _font_weight_for_css(font_detail, variant)
        font_style = _font_style_for_css(variant)
        family_names = {
            declared_family,
            " ".join(declared_family.replace("_", " ").split()),
            font_detail.family_name,
            font_detail.full_name,
            font_detail.postscript_name,
        }
        for family_name in sorted(name for name in family_names if name):
            key = (family_name, source_url, font_weight, font_style)
            if key in seen:
                continue
            seen.add(key)
            rules.append(
                "@font-face { "
                f'font-family: "{_css_string(family_name)}"; '
                f'src: url("{_css_url_value(source_url)}"); '
                f"font-weight: {font_weight}; "
                f"font-style: {font_style}; "
                "font-display: swap; "
                "}"
            )

    return "\n".join(rules)


def _tailwind_fallback_css_for_slide_html(slide_html: str) -> str:
    if not slide_html:
        return ""

    class_values = re.findall(
        r"\bclass\s*=\s*(['\"])(.*?)\1",
        slide_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    classes: Set[str] = set()
    for _quote, class_value in class_values:
        classes.update(token for token in class_value.split() if token)

    static_rules = {
        "absolute": "position:absolute;",
        "relative": "position:relative;",
        "inset-0": "inset:0;",
        "overflow-hidden": "overflow:hidden;",
        "overflow-visible": "overflow:visible;",
        "flex": "display:flex;",
        "flex-col": "flex-direction:column;",
        "justify-center": "justify-content:center;",
        "items-center": "align-items:center;",
        "text-left": "text-align:left;",
        "text-center": "text-align:center;",
        "text-right": "text-align:right;",
        "font-bold": "font-weight:700;",
        "w-full": "width:100%;",
        "h-full": "height:100%;",
        "min-h-[1.2em]": "min-height:1.2em;",
        "object-cover": "object-fit:cover;",
        "pointer-events-none": "pointer-events:none;",
    }
    spacing_scale = {"5": "1.25rem"}

    rules: List[str] = []
    seen: Set[str] = set()

    def append_rule(class_name: str, declarations: str) -> None:
        if class_name in seen:
            return
        seen.add(class_name)
        rules.append(
            f'[class~="{_css_attribute_value(class_name)}"]{{{declarations}}}'
        )

    for class_name in sorted(classes):
        if class_name in static_rules:
            append_rule(class_name, static_rules[class_name])
            continue

        match = re.fullmatch(r"(left|top|right|bottom)-\[(.+)\]", class_name)
        if match:
            append_rule(class_name, f"{match.group(1)}:{match.group(2)};")
            continue

        match = re.fullmatch(r"([wh])-\[(.+)\]", class_name)
        if match:
            property_name = "width" if match.group(1) == "w" else "height"
            append_rule(class_name, f"{property_name}:{match.group(2)};")
            continue

        match = re.fullmatch(r"mb-(\d+)", class_name)
        if match and match.group(1) in spacing_scale:
            append_rule(class_name, f"margin-bottom:{spacing_scale[match.group(1)]};")
            continue

        match = re.fullmatch(r"rotate-\[(.+)\]", class_name)
        if match:
            append_rule(class_name, f"transform:rotate({match.group(1)});")
            continue

        match = re.fullmatch(
            r"bg-\[(#[0-9A-Fa-f]{3,8}|rgba?\([^\]]+\))\]",
            class_name,
        )
        if match:
            append_rule(class_name, f"background-color:{match.group(1)};")
            continue

        match = re.fullmatch(
            r"text-\[(#[0-9A-Fa-f]{3,8}|rgba?\([^\]]+\))\]",
            class_name,
        )
        if match:
            append_rule(class_name, f"color:{match.group(1)};")
            continue

        match = re.fullmatch(r"text-\[([0-9.]+(?:px|rem|em|%)?)\]", class_name)
        if match:
            size = match.group(1)
            if re.fullmatch(r"[0-9.]+", size):
                size = f"{size}px"
            append_rule(class_name, f"font-size:{size};")
            continue

        match = re.fullmatch(r"font-\[['\"](.+)['\"]\]", class_name)
        if match:
            family = match.group(1)
            append_rule(
                class_name,
                f'font-family:"{_css_string(family)}", Arial, sans-serif;',
            )

    return "\n".join(rules)


def _app_data_directory() -> str:
    app_data_dir = get_app_data_directory_env() or "/tmp/presenton"
    os.makedirs(app_data_dir, exist_ok=True)
    return app_data_dir


def _get_fonts_directory() -> str:
    fonts_dir = os.path.join(_app_data_directory(), "fonts")
    os.makedirs(fonts_dir, exist_ok=True)
    return fonts_dir


def _get_template_preview_session_dir(session_id: uuid.UUID) -> str:
    session_dir = os.path.join(
        get_uploads_directory(), "template-previews", str(session_id)
    )
    os.makedirs(session_dir, exist_ok=True)
    return session_dir


def _chart_js_url() -> str:
    return absolute_fastapi_asset_url(CHART_JS_SCRIPT_PATH)


def _chart_datalabels_url() -> str:
    return absolute_fastapi_asset_url(CHART_DATALABELS_SCRIPT_PATH)


def _build_slide_preview_html(
    slide_html: str,
    font_css: str,
    font_links: str = "",
    width: int = PREVIEW_WIDTH,
    height: int = PREVIEW_HEIGHT,
) -> str:
    fastapi_base = absolute_fastapi_asset_url("/").rstrip("/") + "/"
    tailwind_browser_url = absolute_fastapi_asset_url(
        TAILWIND_BROWSER_SCRIPT_PATH
    )
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <base href="{fastapi_base}" />
  <script src="{html.escape(tailwind_browser_url, quote=True)}"></script>
  <script src="{html.escape(_chart_js_url(), quote=True)}"></script>
  <script src="{html.escape(_chart_datalabels_url(), quote=True)}"></script>
  {font_links}
  <style>
    html,
    body {{
      width: {width}px;
      height: {height}px;
      margin: 0;
      padding: 0;
      overflow: hidden;
      background: #ffffff;
    }}

    *,
    *::before,
    *::after {{
      box-sizing: border-box;
    }}

    #slide-preview-root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      margin: 0;
      padding: 0;
      overflow: hidden;
      background: #ffffff;
    }}

    .slide-container {{
      width: {width}px;
      height: {height}px;
      margin: 0;
      display: flex;
      align-items: flex-start;
      justify-content: center;
      overflow: hidden;
    }}

    .slide-content {{
      position: relative;
      width: {width}px;
      height: {height}px;
      margin: 0;
      flex: 0 0 auto;
      overflow: hidden;
      box-shadow: none;
    }}

    img,
    svg,
    video,
    canvas {{
      max-width: none;
    }}

    {font_css or ""}
  </style>
</head>
<body>
  <div id="slide-preview-root">{slide_html}</div>
</body>
</html>"""


async def render_pptx_slides_to_images(
    modified_pptx_path: str,
    font_paths_for_install: List[str],
    max_slides: Optional[int],
    logger,
    font_stylesheet_urls: Optional[List[str]] = None,
    preview_fonts: Optional[Dict[str, str]] = None,
) -> List[str]:
    url_font_css, covered_font_faces, inline_preview_fonts = await asyncio.to_thread(
        _preview_font_css_and_inline_fonts,
        preview_fonts,
        logger,
    )
    local_font_css = ""
    if font_paths_for_install:
        local_font_css = await asyncio.to_thread(
            _font_face_css_for_local_fonts,
            font_paths_for_install,
            covered_font_faces,
            logger,
        )
        logger.info("Prepared custom font CSS for JSON preview rendering")

    pptx_document = await EXPORT_TASK_SERVICE.convert_pptx_to_json(modified_pptx_path)
    if not pptx_document.layouts:
        raise HTTPException(status_code=500, detail="PPTX-to-JSON returned no slides")

    slide_layouts = pptx_document.layouts
    if max_slides:
        slide_layouts = slide_layouts[:max_slides]

    width, height = await asyncio.to_thread(
        _preview_dimensions_from_pptx,
        modified_pptx_path,
    )
    logger.info(
        f"Rendering {len(slide_layouts)} slide previews from PPTX-to-JSON at {width}x{height}"
    )

    fonts: Dict[str, object] = {
        family: _preview_asset_url_to_data_uri(url)
        for family, url in inline_preview_fonts.items()
    }
    font_css = "\n".join(css for css in (url_font_css, local_font_css) if css)
    if font_css:
        fonts["css"] = font_css
    if font_stylesheet_urls:
        if preview_fonts:
            fonts.update(
                {
                    f"stylesheet_{index}": url
                    for index, url in enumerate(font_stylesheet_urls)
                    if url
                }
            )
        else:
            fonts["fonts"] = font_stylesheet_urls

    rendered = await EXPORT_TASK_SERVICE.render_jsons_to_images(
        data=slide_layouts,
        width=width,
        height=height,
        fonts=fonts or None,
    )
    if len(rendered.paths) != len(slide_layouts):
        raise HTTPException(
            status_code=500,
            detail=(
                "PPTX preview renderer returned an unexpected slide count: "
                f"expected {len(slide_layouts)}, got {len(rendered.paths)}"
            ),
        )
    logger.info(
        f"Rendered {len(rendered.paths)} JSON slide previews in one Chromium task"
    )
    return rendered.paths


def _font_variants_by_normalized_name(pptx_path: str) -> Dict[str, Set[str]]:
    font_variants = extract_used_font_variants_from_pptx(pptx_path)
    normalized_variants: Dict[str, Set[str]] = {}
    for font_name, variants in font_variants.items():
        normalized_name = normalize_font_family_name(font_name)
        if normalized_name:
            normalized_variants.setdefault(normalized_name, set()).update(variants)
    return normalized_variants


def _variants_for_font_name(
    font_name: str, variants_by_normalized_name: Dict[str, Set[str]]
) -> List[str]:
    return normalize_font_variants(
        variants_by_normalized_name.get(normalize_font_family_name(font_name))
    )


def _font_variant_display_name(font_name: str, variant: str) -> str:
    labels = {
        "regular": "Regular",
        "bold": "Bold",
        "italic": "Italic",
        "bold_italic": "Bold Italic",
    }
    return f"{font_name} {labels.get(variant, variant.replace('_', ' ').title())}"


def _font_info_entry(
    font_name: str,
    url: Optional[str],
    variant: str,
    original_name: Optional[str] = None,
) -> FontInfo:
    family_name = normalize_font_family_name(font_name)
    if not family_name:
        family_name = font_name
    return FontInfo(
        name=_font_variant_display_name(family_name, variant),
        url=url,
        original_name=original_name or font_name,
        family_name=family_name,
        variant=variant,
        variants=[variant],
    )


def _font_info_entries(
    fonts_data: List[FontInfoData],
    variants_by_normalized_name: Dict[str, Set[str]],
    original_names_by_normalized_variant: Optional[Dict[Tuple[str, str], str]] = None,
) -> List[FontInfo]:
    entries: List[FontInfo] = []
    for font_data in fonts_data:
        if len(font_data) == 3:
            name, url, explicit_variants = font_data
            variants = normalize_font_variants(explicit_variants)
        else:
            name, url = font_data
            variants = _variants_for_font_name(name, variants_by_normalized_name)
        for variant in variants:
            original_name = (original_names_by_normalized_variant or {}).get(
                (normalize_font_family_name(name), variant)
            )
            entries.append(_font_info_entry(name, url, variant, original_name))
    return entries


def _original_names_by_normalized_variant(
    font_variants: Dict[str, Set[str]],
) -> Dict[Tuple[str, str], str]:
    originals: Dict[Tuple[str, str], str] = {}
    for original_name, variants in font_variants.items():
        normalized_name = normalize_font_family_name(original_name)
        if not normalized_name:
            continue
        for variant in normalize_font_variants(variants):
            originals.setdefault((normalized_name, variant), original_name)
    return originals


def _font_detail_variant(font_detail: FontDetail, filename: str = "") -> str:
    compact_metadata = " ".join(
        value or ""
        for value in (
            font_detail.subfamily_name,
            font_detail.full_name,
            font_detail.postscript_name,
            filename,
        )
    ).lower()
    compact_metadata = "".join(char for char in compact_metadata if char.isalnum())
    italic = "italic" in compact_metadata or "oblique" in compact_metadata
    if font_detail.weight_class is not None:
        if font_detail.weight_class == 700:
            bold = True
        elif font_detail.weight_class == 400:
            bold = False
        else:
            return "unsupported"
    else:
        bold = "bold" in compact_metadata or "gras" in compact_metadata
        unsupported_weight = any(
            token in compact_metadata
            for token in ("semibold", "demibold", "medium", "extrabold", "black")
        )
        if unsupported_weight and not bold:
            return "unsupported"
    if bold and italic:
        return "bold_italic"
    if bold:
        return "bold"
    if italic:
        return "italic"
    return "regular"


def _font_variant_family_name(font_name: str, variant: str) -> str:
    # The regular face carries the plain family name: decks, previews and
    # exported PPTX text runs then name the real family, which is what
    # PowerPoint matches (style comes from the b/i run attributes). Other
    # variants keep a distinct name because each one maps to its own file.
    if variant == "regular":
        return font_name
    return _font_variant_display_name(font_name, variant)


def _font_name_has_explicit_variant(font_name: str) -> bool:
    return bool(font_name and normalize_font_family_name(font_name) != font_name.strip())


def _actual_uploaded_font_name(
    detail: FontDetail,
    variant: str,
    font_filename: str,
) -> str:
    if variant == "regular" and detail.family_name:
        family_name = normalize_font_family_name(detail.family_name)
        if family_name:
            return family_name
    if detail.full_name:
        return detail.full_name
    if detail.family_name:
        family_name = normalize_font_family_name(detail.family_name)
        return _font_variant_family_name(family_name or detail.family_name, variant)

    filename_family = normalize_font_family_name(
        os.path.splitext(os.path.basename(font_filename))[0]
    )
    return _font_variant_family_name(filename_family or font_filename, variant)


def _direct_upload_replacement_font_name(
    original_name: str,
    requested_variant: str,
    uploaded_variant: str,
    detail: FontDetail,
    font_filename: str,
) -> str:
    actual_font_name = _actual_uploaded_font_name(
        detail, uploaded_variant, font_filename
    )
    original_family_name = normalize_font_family_name(original_name)
    if (
        not original_family_name
        or not _font_name_has_explicit_variant(original_name)
        or requested_variant != uploaded_variant
    ):
        return actual_font_name

    uploaded_name_candidates = (
        detail.family_name,
        detail.full_name,
        detail.postscript_name,
        os.path.splitext(os.path.basename(font_filename))[0],
    )
    for candidate in uploaded_name_candidates:
        if normalize_font_family_name(candidate) == original_family_name:
            return _font_variant_family_name(original_family_name, requested_variant)

    return actual_font_name


def _write_bytes_to_path(path: str, data: bytes) -> None:
    with open(path, "wb") as file:
        file.write(data)


def _strip_trailing_modified_suffix(name: str) -> str:
    cleaned_name = (name or "").strip()
    lowered_name = cleaned_name.casefold()
    for suffix in ("-modified", "_modified", " modified"):
        if lowered_name.endswith(suffix):
            return cleaned_name[: -len(suffix)].rstrip(" -_")
    return cleaned_name


def _build_modified_pptx_filename(original_filename: str) -> str:
    safe_filename = os.path.basename((original_filename or "").strip())
    stem, extension = os.path.splitext(safe_filename)
    base_stem = _strip_trailing_modified_suffix(stem) or stem.strip() or "presentation"
    return f"{base_stem}-modified{extension or '.pptx'}"


def _raise_if_font_check_upload_too_large(size: int | None) -> None:
    if size is not None and size >= MAX_FONT_CHECK_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail=FONT_CHECK_UPLOAD_SIZE_ERROR)


def _validate_pptx_package(pptx_path: str) -> None:
    try:
        with zipfile.ZipFile(pptx_path, "r") as archive:
            bad_member = archive.testzip()
            names = set(archive.namelist())
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise HTTPException(
            status_code=400,
            detail=INVALID_PPTX_UPLOAD_ERROR,
        ) from exc

    has_slide = any(
        name.startswith("ppt/slides/slide") and name.endswith(".xml")
        for name in names
    )
    if (
        bad_member
        or "[Content_Types].xml" not in names
        or "ppt/presentation.xml" not in names
        or not has_slide
    ):
        raise HTTPException(status_code=400, detail=INVALID_PPTX_UPLOAD_ERROR)


def _resolve_template_preview_slide_cap(max_slides: Optional[int]) -> int:
    if max_slides is None:
        return MAX_TEMPLATE_PREVIEW_SLIDES
    if max_slides < 1:
        raise HTTPException(
            status_code=400,
            detail="max_slides must be greater than zero",
        )
    return min(max_slides, MAX_TEMPLATE_PREVIEW_SLIDES)


def _relationship_target_path(base_dir: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return os.path.normpath(os.path.join(base_dir, target)).replace(os.sep, "/")


def _parse_opc_xml_part(data: bytes):
    """Parse an OPC XML part without letting lxml rewrite its namespace prefixes."""
    # lxml keeps the original namespace prefixes (including default namespaces),
    # so parts stay readable by consumers that match literal tag names.
    parser = lxml_etree.XMLParser(resolve_entities=False, no_network=True)
    return lxml_etree.fromstring(data, parser=parser)


def _serialize_opc_xml_part(root, original: bytes) -> bytes:
    """Serialize a parsed part, reusing the original XML declaration and encoding."""
    docinfo = root.getroottree().docinfo
    encoding = docinfo.encoding or "UTF-8"
    declaration_match = XML_DECLARATION_PATTERN.match(original)
    if declaration_match is None or encoding.replace("-", "").upper() not in (
        "UTF8",
        "ASCII",
    ):
        return lxml_etree.tostring(
            root,
            xml_declaration=True,
            encoding=encoding,
            standalone=docinfo.standalone,
        )
    body = lxml_etree.tostring(root, xml_declaration=False, encoding=encoding)
    return declaration_match.group(0) + body


def _trim_pptx_to_max_slides(
    pptx_path: str,
    max_slides: int,
    temp_dir: str,
    logger,
) -> str:
    try:
        with zipfile.ZipFile(pptx_path, "r") as archive:
            presentation_part = "ppt/presentation.xml"
            rels_part = "ppt/_rels/presentation.xml.rels"
            content_types_part = "[Content_Types].xml"
            presentation_bytes = archive.read(presentation_part)
            rels_bytes = archive.read(rels_part)
            presentation_xml = _parse_opc_xml_part(presentation_bytes)
            rels_xml = _parse_opc_xml_part(rels_bytes)
            slide_id_list = presentation_xml.find("p:sldIdLst", PPT_NS)
            if slide_id_list is None:
                raise ValueError("PPTX presentation is missing slide references")

            slide_ids = list(slide_id_list.findall("p:sldId", PPT_NS))
            if len(slide_ids) <= max_slides:
                return pptx_path

            rels_by_id = {
                rel.get("Id"): rel
                for rel in rels_xml.findall(f"{{{REL_NS}}}Relationship")
            }
            rel_attr = f"{{{PPT_NS['r']}}}id"
            removed_parts: set[str] = set()
            removed_part_names: set[str] = set()
            for slide_id in slide_ids[max_slides:]:
                slide_id_list.remove(slide_id)
                rel = rels_by_id.get(slide_id.get(rel_attr))
                if rel is None:
                    continue
                rels_xml.remove(rel)
                target = rel.get("Target") or ""
                if target:
                    slide_path = _relationship_target_path("ppt", target)
                    removed_parts.add(slide_path)
                    removed_parts.add(
                        slide_path.replace("ppt/slides/", "ppt/slides/_rels/")
                        + ".rels"
                    )
                    removed_part_names.add(f"/{slide_path}")

            content_types_bytes = archive.read(content_types_part)
            trimmed_content_types_bytes = content_types_bytes
            if removed_part_names:
                content_types_xml = _parse_opc_xml_part(content_types_bytes)
                removed_overrides = [
                    override
                    for override in content_types_xml
                    if override.get("PartName") in removed_part_names
                ]
                for override in removed_overrides:
                    content_types_xml.remove(override)
                if removed_overrides:
                    trimmed_content_types_bytes = _serialize_opc_xml_part(
                        content_types_xml, content_types_bytes
                    )

            output_path = os.path.join(
                temp_dir,
                f"{Path(pptx_path).stem}-first-{max_slides}.pptx",
            )
            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as output:
                for member in archive.infolist():
                    if member.filename in removed_parts:
                        continue
                    if member.filename == presentation_part:
                        output.writestr(
                            member,
                            _serialize_opc_xml_part(presentation_xml, presentation_bytes),
                        )
                    elif member.filename == rels_part:
                        output.writestr(
                            member, _serialize_opc_xml_part(rels_xml, rels_bytes)
                        )
                    elif member.filename == content_types_part:
                        output.writestr(member, trimmed_content_types_bytes)
                    else:
                        output.writestr(member, archive.read(member.filename))
            logger.info(
                f"Trimmed PPTX from {len(slide_ids)} to {max_slides} slides for template preview"
            )
            return output_path
    except HTTPException:
        raise
    except (
        KeyError,
        OSError,
        zipfile.BadZipFile,
        lxml_etree.LxmlError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=400,
            detail="Failed to prepare PPTX slide preview. The file may be corrupted or unsupported.",
        ) from exc


async def check_fonts_in_pptx_handler(pptx_file: UploadFile) -> FontCheckResponse:
    """
    Extract fonts from a PPTX file and check their availability in the packaged catalog.

    Returns:
        FontCheckResponse with available and unavailable fonts
    """
    # Validate PPTX file
    filename = getattr(pptx_file, "filename", "") or ""
    if not filename.lower().endswith(".pptx"):
        raise HTTPException(
            status_code=400, detail="Invalid file type. Expected PPTX file"
        )
    _raise_if_font_check_upload_too_large(getattr(pptx_file, "size", None))

    with tempfile.TemporaryDirectory() as temp_dir:
        # Save uploaded PPTX file
        pptx_path = os.path.join(temp_dir, "presentation.pptx")
        pptx_content = await pptx_file.read()
        _raise_if_font_check_upload_too_large(len(pptx_content))
        await asyncio.to_thread(_write_bytes_to_path, pptx_path, pptx_content)
        await asyncio.to_thread(_validate_pptx_package, pptx_path)
        font_variants_by_name = await asyncio.to_thread(
            extract_used_font_variants_from_pptx, pptx_path
        )
        variants_by_normalized_name = await asyncio.to_thread(
            _font_variants_by_normalized_name, pptx_path
        )
        original_names_by_normalized_variant = _original_names_by_normalized_variant(
            font_variants_by_name
        )

        (
            available_fonts_data,
            unavailable_fonts_data,
        ) = await get_available_and_unavailable_fonts_for_pptx(pptx_path, temp_dir)

        available_font_entries = _font_info_entries(
            available_fonts_data,
            variants_by_normalized_name,
            original_names_by_normalized_variant,
        )
        unavailable_font_entries: List[FontInfo] = []

        if unavailable_fonts_data:
            uploaded_fonts_by_variant = await get_font_uploads_for_names_by_variant(
                [font_data[0] for font_data in unavailable_fonts_data]
            )
            for font_data in unavailable_fonts_data:
                font_name = font_data[0]
                font_url = font_data[1]
                variants = (
                    normalize_font_variants(font_data[2])
                    if len(font_data) == 3
                    else _variants_for_font_name(
                        font_name, variants_by_normalized_name
                    )
                )
                uploaded_variants = uploaded_fonts_by_variant.get(font_name, {})
                for variant in variants:
                    original_name = original_names_by_normalized_variant.get(
                        (normalize_font_family_name(font_name), variant)
                    )
                    font_upload = uploaded_variants.get(variant)
                    if font_upload:
                        available_font_entries.append(
                            _font_info_entry(
                                font_name,
                                await get_font_upload_url(font_upload),
                                variant,
                                original_name,
                            )
                        )
                    else:
                        unavailable_font_entries.append(
                            _font_info_entry(
                                font_name, font_url, variant, original_name
                            )
                        )

        return FontCheckResponse(
            available_fonts=available_font_entries,
            unavailable_fonts=unavailable_font_entries,
        )


async def _build_upload_preview_font_urls(
    raw_fonts: Set[str],
    found_embedded_fonts_with_url: Dict[str, str],
    font_mapping: Dict[str, str],
    custom_font_files: List[Tuple[str, str]],
    font_upload_pairs: List[Tuple[str, str]],
    original_font_names: Optional[List[str]],
    font_variant_mapping: Dict[str, Dict[str, str]],
    variants_by_normalized_name: Dict[str, Set[str]],
    logger,
) -> Dict[str, str]:
    fonts: Dict[str, str] = {}
    for name, url in found_embedded_fonts_with_url.items():
        actual_name = font_mapping.get(name, name)
        fonts[actual_name] = url
        logger.info(f"Added embedded font: {actual_name} -> {url}")

    if font_upload_pairs:
        font_urls = _public_urls_for_local_paths(
            [dest for dest, _ in font_upload_pairs]
        )
        for (font_path, original_name), font_url in zip(custom_font_files, font_urls):
            detail = await asyncio.to_thread(get_font_details, font_path)
            variant = _font_detail_variant(detail, os.path.basename(font_path))
            actual_name = (
                (font_variant_mapping.get(original_name) or {}).get(variant)
                or font_mapping.get(original_name)
                or detail.full_name
                or detail.family_name
                or original_name
            )
            fonts[actual_name] = font_url
            logger.info(f"Added custom font: {actual_name} -> {font_url}")

    logger.info("Checking the packaged font catalog")
    all_fonts = set(raw_fonts)
    normalized_original_font_names = {
        normalize_font_family_name(name) for name in (original_font_names or [])
    }
    replaced_names = set(normalized_original_font_names)
    replaced_names.update(font_mapping.keys())
    replaced_names.update(found_embedded_fonts_with_url.keys())
    all_fonts = {
        normalize_font_family_name(f) for f in all_fonts if f not in replaced_names
    }
    fonts_to_check = sorted(font for font in all_fonts if font)

    del variants_by_normalized_name
    for font in fonts_to_check:
        # Common system fonts (Arial, Calibri, ...) resolve to a packaged
        # substitute served under the original name.
        font_url = resolve_font_asset_url(font)
        if font_url:
            fonts[font] = font_url
            logger.info(f"Added packaged font: {font} -> {font_url}")

    logger.info(f"Found {len(fonts)} available embedded, custom, or packaged fonts")
    return fonts


async def upload_fonts_and_preview_handler(
    pptx_file: UploadFile,
    font_files: Optional[List[UploadFile]] = None,
    original_font_names: Optional[List[str]] = None,
    google_font_original_names: Optional[List[str]] = None,
    google_font_replacement_names: Optional[List[str]] = None,
    google_font_names: Optional[List[str]] = None,
    google_font_urls: Optional[List[str]] = None,
    max_slides: Optional[int] = None,
    upload_fonts: bool = True,
    get_slide_images: bool = True,
    upload_presentation: bool = True,
    temp_dir: Optional[str] = None,
) -> FontsUploadAndSlidesPreviewResponse:
    """
    Upload custom fonts, replace them in the PPTX, generate preview images.

    Args:
        pptx_file: PPTX file to modify
        font_files: List of font files to use as replacements
        original_font_names: Original font names in PPTX to replace

    Returns:
        UploadPreviewResponse with slide preview URLs and modified PPTX URL
    """
    num_font_files = len(font_files or [])
    num_original_names = len(original_font_names or [])
    # If one is provided without the other
    if (num_font_files and not num_original_names) or (
        num_original_names and not num_font_files
    ):
        raise HTTPException(
            status_code=400,
            detail="Both font_files and original_font_names must be provided together",
        )
    if num_font_files != num_original_names:
        raise HTTPException(
            status_code=400,
            detail="Number of font files must match number of original font names",
        )
    selected_google_fonts, google_font_replacements = _selected_google_font_maps(
        google_font_original_names,
        google_font_replacement_names,
        google_font_names,
        google_font_urls,
    )

    # Validate PPTX file
    filename = getattr(pptx_file, "filename", "") or ""
    if not filename.lower().endswith(".pptx"):
        raise HTTPException(
            status_code=400, detail="Invalid file type. Expected PPTX file"
        )

    logger = _PreviewLogger()
    slide_cap = _resolve_template_preview_slide_cap(max_slides)

    logger.info(f"Processing font upload and preview for {num_font_files} fonts")

    temp_dir_context = (
        contextlib.nullcontext(temp_dir) if temp_dir else tempfile.TemporaryDirectory()
    )
    with temp_dir_context as temp_dir:
        # Save uploaded PPTX file
        pptx_path = os.path.join(temp_dir, "presentation.pptx")
        pptx_content = await pptx_file.read()
        await asyncio.to_thread(_write_bytes_to_path, pptx_path, pptx_content)
        await asyncio.to_thread(_validate_pptx_package, pptx_path)
        logger.info(f"Saved PPTX file to {pptx_path}")
        pptx_path = await asyncio.to_thread(
            _trim_pptx_to_max_slides,
            pptx_path,
            slide_cap,
            temp_dir,
            logger,
        )
        variants_by_normalized_name = await asyncio.to_thread(
            _font_variants_by_normalized_name, pptx_path
        )

        session_id = uuid.uuid4()
        session_dir = _get_template_preview_session_dir(session_id)

        (
            raw_fonts,
            found_embedded_fonts_with_url,
            font_mapping,
            custom_font_files,
            modified_pptx_path,
            font_paths_for_install,
            font_upload_pairs,
            embedded_font_aliases,
            protected_embedded_font_names,
            font_variant_mapping,
        ) = await upload_fonts_and_fix_fonts_in_pptx(
            pptx_path=pptx_path,
            temp_dir=temp_dir,
            original_filename=filename,
            font_files=font_files,
            original_font_names=original_font_names,
            google_font_replacements=google_font_replacements,
            logger=logger,
            session_dir=session_dir,
            upload_fonts=upload_fonts,
        )
        replaced_font_names = [
            *(original_font_names or []),
            *google_font_replacements.keys(),
        ]
        fonts = await _build_upload_preview_font_urls(
            raw_fonts=raw_fonts,
            found_embedded_fonts_with_url=found_embedded_fonts_with_url,
            font_mapping=font_mapping,
            custom_font_files=custom_font_files,
            font_upload_pairs=font_upload_pairs,
            original_font_names=replaced_font_names,
            font_variant_mapping=font_variant_mapping,
            variants_by_normalized_name=variants_by_normalized_name,
            logger=logger,
        )
        fonts.update(selected_google_fonts)
        slide_image_paths: List[str] = []
        if get_slide_images:
            slide_image_paths = await create_slide_previews(
                modified_pptx_path=modified_pptx_path,
                temp_dir=temp_dir,
                font_paths_for_install=font_paths_for_install,
                font_mapping=font_mapping,
                explicit_font_aliases=embedded_font_aliases,
                protected_font_names=protected_embedded_font_names,
                max_slides=slide_cap,
                logger=logger,
                session_dir=session_dir,
                preview_fonts=fonts,
            )

        modified_pptx_path_out = ""
        if upload_presentation:
            modified_pptx_path_out = await upload_presentations(
                modified_pptx_path=modified_pptx_path,
                logger=logger,
                session_dir=session_dir,
            )

        slide_image_urls: List[str] = []
        if get_slide_images:
            slide_image_urls = _public_urls_for_local_paths(slide_image_paths)
        modified_pptx_url = modified_pptx_path
        if upload_presentation:
            modified_pptx_url = _public_urls_for_local_paths([modified_pptx_path_out])[0]
        logger.info("Generated public URLs")

        logger.info(
            f"Upload and preview completed successfully with {len(fonts)} total fonts"
        )

        return FontsUploadAndSlidesPreviewResponse(
            slide_image_urls=slide_image_urls,
            pptx_url=modified_pptx_url,
            modified_pptx_url=modified_pptx_url,
            fonts=fonts,
        )


def _add_google_font_replacements_to_mapping(
    google_font_replacements: Optional[Dict[str, str]],
    font_mapping: Dict[str, str],
    font_variant_mapping: Dict[str, Dict[str, str]],
    logger,
) -> None:
    if not google_font_replacements:
        return

    for original_name, replacement_name in google_font_replacements.items():
        original_name = (original_name or "").strip()
        replacement_name = (replacement_name or "").strip()
        if not original_name or not replacement_name:
            continue
        if original_name in font_mapping:
            logger.info(
                f"Skipping packaged font mapping for {original_name}; custom font mapping already exists"
            )
            continue

        font_mapping[original_name] = replacement_name
        if _font_name_has_explicit_variant(original_name):
            requested_variant = _font_style_variant(original_name, None, [])
            font_variant_mapping.setdefault(original_name, {})[
                requested_variant
            ] = replacement_name
            original_family_name = normalize_font_family_name(original_name)
            if original_family_name:
                font_variant_mapping.setdefault(original_family_name, {})[
                    requested_variant
                ] = replacement_name

        logger.info(f"Packaged font mapping: {original_name} -> {replacement_name}")


async def upload_fonts_and_fix_fonts_in_pptx(
    pptx_path: str,
    temp_dir: str,
    original_filename: str,
    font_files: Optional[List[UploadFile]],
    original_font_names: Optional[List[str]],
    logger,
    session_dir: str,
    upload_fonts: bool = True,
    google_font_replacements: Optional[Dict[str, str]] = None,
) -> Tuple[
    Set[str],
    Dict[str, str],
    Dict[str, str],
    List[Tuple[str, str]],
    str,
    List[str],
    List[Tuple[str, str]],
    Dict[str, str],
    List[str],
    Dict[str, Dict[str, str]],
]:
    (
        raw_fonts,
        emb_font_details,
        emb_font_paths,
    ) = await asyncio.to_thread(
        extract_raw_fonts_and_embedded_details,
        pptx_path,
        temp_dir,
    )
    logger.info("Extracted raw fonts and embedded details")

    if upload_fonts:
        (
            found_embedded_fonts_with_url,
            found_embedded_fonts_with_path,
            embedded_actual_names,
        ) = await _prepare_embedded_fonts(
            raw_fonts,
            emb_font_details,
            emb_font_paths,
            temp_dir,
            logger,
        )
        logger.info("Prepared embedded fonts")
    else:
        found_embedded_fonts_with_url = {}
        found_embedded_fonts_with_path = {}
        embedded_actual_names = {}

    custom_font_files, font_mapping, font_variant_mapping = await _save_uploaded_fonts_to_temp(
        font_files, original_font_names, temp_dir, logger
    )
    logger.info("Saved uploaded fonts to temp")
    _add_google_font_replacements_to_mapping(
        google_font_replacements,
        font_mapping,
        font_variant_mapping,
        logger,
    )

    embedded_font_aliases: Dict[str, str] = {}
    protected_embedded_font_names = list(found_embedded_fonts_with_path.keys())

    font_paths_for_install: List[str] = [
        font_path for font_path, _ in custom_font_files
    ]
    font_paths_for_install.extend(found_embedded_fonts_with_path.values())

    variants_by_normalized_name = await asyncio.to_thread(
        _font_variants_by_normalized_name, pptx_path
    )
    explicit_source_font_names = [
        *(original_font_names or []),
        *(google_font_replacements or {}).keys(),
    ]
    original_font_name_set = {name for name in explicit_source_font_names if name}
    explicitly_replaced = {
        normalize_font_family_name(name) for name in explicit_source_font_names
    }
    embedded_replaced = set(found_embedded_fonts_with_path.keys())
    normalized_embedded_replaced = {
        normalize_font_family_name(name) for name in embedded_replaced
    }
    candidate_uploaded_fonts = [
        font_name
        for font_name in raw_fonts
        if font_name not in original_font_name_set
        and normalize_font_family_name(font_name) not in explicitly_replaced
        and font_name not in embedded_replaced
        and normalize_font_family_name(font_name) not in normalized_embedded_replaced
    ]
    uploaded_fonts_by_variant = await get_font_uploads_for_names_by_variant(
        candidate_uploaded_fonts
    )
    if uploaded_fonts_by_variant:
        unique_uploaded_fonts = list(
            {
                font_upload.id: font_upload
                for variants in uploaded_fonts_by_variant.values()
                for font_upload in variants.values()
            }.values()
        )
        downloaded_paths = await download_font_uploads(
            unique_uploaded_fonts, temp_dir
        )
        appended_downloads: Set[str] = set()
        for original_name in candidate_uploaded_fonts:
            required_variants = _variants_for_font_name(
                original_name, variants_by_normalized_name
            )
            uploaded_variants = uploaded_fonts_by_variant.get(original_name, {})
            matched_uploads = [
                uploaded_variants[variant]
                for variant in required_variants
                if variant in uploaded_variants
            ]
            if not matched_uploads:
                continue

            for font_upload in matched_uploads:
                downloaded_path = downloaded_paths.get(font_upload.id)
                if downloaded_path and downloaded_path not in appended_downloads:
                    font_paths_for_install.append(downloaded_path)
                    appended_downloads.add(downloaded_path)

            if len(matched_uploads) != len(required_variants):
                logger.info(
                    f"Partial uploaded font coverage for {original_name}: "
                    f"matched {len(matched_uploads)}/"
                    f"{len(required_variants)} variants"
                )
                continue

            variant_replacement_names: Dict[str, str] = {}
            normalized_original_name = normalize_font_family_name(original_name)
            replacement_family_name = normalized_original_name or original_name
            for variant, font_upload in uploaded_variants.items():
                if variant not in required_variants:
                    continue
                replacement_name = _font_variant_family_name(
                    replacement_family_name, variant
                )
                variant_replacement_names[variant] = replacement_name
                found_embedded_fonts_with_url[replacement_name] = (
                    await get_font_upload_url(font_upload)
                )
            font_variant_mapping.setdefault(original_name, {}).update(
                variant_replacement_names
            )
            if normalized_original_name:
                font_variant_mapping.setdefault(normalized_original_name, {}).update(
                    variant_replacement_names
                )

            actual_name = (
                variant_replacement_names.get("regular")
                or next(iter(variant_replacement_names.values()))
            )
            font_mapping[original_name] = actual_name
            logger.info(
                f"Font upload mapping: {original_name} -> {actual_name} "
                f"({', '.join(required_variants)})"
            )

    # Replace fonts in PPTX using python-pptx
    modified_pptx_filename = _build_modified_pptx_filename(original_filename)
    modified_pptx_path = os.path.join(temp_dir, modified_pptx_filename)
    if font_mapping:
        logger.info("Replacing fonts in PPTX")
        await asyncio.to_thread(
            replace_fonts_in_pptx,
            pptx_path,
            font_mapping,
            modified_pptx_path,
            font_variant_mapping,
        )
        logger.info("Fonts replaced successfully")
    else:
        modified_pptx_path = pptx_path
        logger.info(
            "No custom fonts provided; using original PPTX without replacement"
        )

    font_upload_pairs: List[Tuple[str, str]] = []
    if upload_fonts:
        for font_path, _original_name in custom_font_files:
            _font_upload, persisted_path = await persist_font_file(
                font_path, os.path.basename(font_path)
            )
            font_upload_pairs.append((persisted_path, font_path))
        if font_upload_pairs:
            logger.info(f"Persisted {len(font_upload_pairs)} reusable font files")

    return (
        raw_fonts,
        found_embedded_fonts_with_url,
        font_mapping,
        custom_font_files,
        modified_pptx_path,
        font_paths_for_install,
        font_upload_pairs,
        embedded_font_aliases,
        protected_embedded_font_names,
        font_variant_mapping,
    )


async def create_slide_previews(
    modified_pptx_path: str,
    temp_dir: str,
    font_paths_for_install: List[str],
    font_mapping: Dict[str, str],
    explicit_font_aliases: Optional[Dict[str, str]],
    protected_font_names: Optional[List[str]],
    max_slides: Optional[int],
    logger,
    session_dir: str,
    font_stylesheet_urls: Optional[List[str]] = None,
    preview_fonts: Optional[Dict[str, str]] = None,
) -> List[str]:
    del temp_dir, font_mapping, explicit_font_aliases, protected_font_names

    screenshot_paths = await render_pptx_slides_to_images(
        modified_pptx_path=modified_pptx_path,
        font_paths_for_install=font_paths_for_install,
        max_slides=max_slides,
        logger=logger,
        font_stylesheet_urls=font_stylesheet_urls,
        preview_fonts=preview_fonts,
    )
    logger.info("Generated slide previews from PPTX-to-JSON with Chromium")

    if not screenshot_paths:
        raise HTTPException(status_code=500, detail="Failed to generate slide images")

    slide_upload_pairs = [
        (os.path.join(session_dir, f"slide_{idx}.png"), screenshot_path)
        for idx, screenshot_path in enumerate(screenshot_paths, start=1)
    ]
    logger.info(f"Persisting {len(slide_upload_pairs)} slide images")
    slide_image_paths = await _persist_files_to_session(slide_upload_pairs)
    logger.info("Persisted slide images")

    return slide_image_paths


async def upload_presentations(
    modified_pptx_path: str,
    logger,
    session_dir: str,
) -> str:
    pptx_upload_pairs = [
        (
            os.path.join(session_dir, os.path.basename(modified_pptx_path)),
            modified_pptx_path,
        ),
    ]
    logger.info("Persisting modified PPTX")
    persisted_paths = await _persist_files_to_session(pptx_upload_pairs)
    logger.info("Persisted PPTX file")

    return persisted_paths[0]


async def _save_uploaded_fonts_to_temp(
    font_files: Optional[List[UploadFile]],
    original_font_names: Optional[List[str]],
    temp_dir: str,
    logger,
) -> Tuple[List[Tuple[str, str]], Dict[str, str], Dict[str, Dict[str, str]]]:
    saved_fonts: List[Tuple[str, str]] = []
    font_mapping: Dict[str, str] = {}
    font_variant_mapping: Dict[str, Dict[str, str]] = {}

    if not font_files or not original_font_names:
        return saved_fonts, font_mapping, font_variant_mapping

    for i, (font_file, original_name) in enumerate(
        zip(font_files, original_font_names)
    ):
        font_filename = safe_font_filename(
            getattr(font_file, "filename", None) or f"font_{i}.ttf"
        )
        font_path = os.path.join(temp_dir, font_filename)

        font_content = await read_upload_with_size_limit(font_file)
        await asyncio.to_thread(_write_bytes_to_path, font_path, font_content)

        saved_fonts.append((font_path, original_name))

        detail = await asyncio.to_thread(get_font_details, font_path)
        uploaded_variant = _font_detail_variant(detail, font_filename)
        requested_variant = (
            _font_style_variant(original_name, None, [])
            if _font_name_has_explicit_variant(original_name)
            else uploaded_variant
        )
        original_family_name = normalize_font_family_name(original_name)
        actual_font_name = _direct_upload_replacement_font_name(
            original_name,
            requested_variant,
            uploaded_variant,
            detail,
            font_filename,
        )
        font_mapping[original_name] = actual_font_name
        font_variant_mapping.setdefault(original_name, {})[
            requested_variant
        ] = actual_font_name
        if original_family_name:
            font_variant_mapping.setdefault(original_family_name, {})[
                requested_variant
            ] = actual_font_name

        logger.info(
            f"Font mapping: {original_name} {requested_variant} -> {actual_font_name} ({font_filename})"
        )

    return saved_fonts, font_mapping, font_variant_mapping


async def _prepare_embedded_fonts(
    raw_fonts: Set[str],
    emb_font_details: List[FontDetail],
    emb_font_paths: List[str],
    temp_dir: str,
    logger,
) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    if not raw_fonts or not emb_font_details:
        return {}, {}, {}

    random_id = str(uuid.uuid4())
    upload_tasks = []

    async def _process_font(
        font_name: str, font_detail: FontDetail, font_path: str
    ) -> Tuple[str, str, str, str]:
        converted_font_path = await asyncio.to_thread(
            convert_eot_to_ttf, font_path, temp_dir
        )
        extension = os.path.splitext(converted_font_path)[1] or ".ttf"
        base_name = font_detail.full_name or font_detail.family_name or font_name
        safe_name = base_name.replace("/", "_")
        embedded_dir = os.path.join(_get_fonts_directory(), "embedded", random_id)
        await asyncio.to_thread(os.makedirs, embedded_dir, exist_ok=True)
        dest_path = os.path.join(embedded_dir, f"{safe_name}{extension}")
        await asyncio.to_thread(shutil.copy2, converted_font_path, dest_path)
        url = _public_urls_for_local_paths([dest_path])[0]
        actual_font_name = (
            font_detail.full_name
            or font_detail.family_name
            or await asyncio.to_thread(extract_font_name_from_file, converted_font_path)
        )
        return font_name, url, converted_font_path, actual_font_name

    for font_name in raw_fonts:
        match_index = get_index_of_matching_font_detail_or_none(
            font_name, emb_font_details
        )
        if match_index is None or match_index >= len(emb_font_paths):
            continue
        font_detail = emb_font_details[match_index]
        font_path = emb_font_paths[match_index]
        upload_tasks.append(
            asyncio.create_task(_process_font(font_name, font_detail, font_path))
        )

    if not upload_tasks:
        return {}, {}, {}

    logger.info(f"Preparing {len(upload_tasks)} embedded fonts for delivery")
    results = await asyncio.gather(*upload_tasks)

    found_urls: Dict[str, str] = {}
    found_paths: Dict[str, str] = {}
    actual_names: Dict[str, str] = {}
    for font_name, url, converted_path, actual_font_name in results:
        found_urls[font_name] = url
        found_paths[font_name] = converted_path
        actual_names[font_name] = actual_font_name

    return found_urls, found_paths, actual_names


async def _download_available_google_fonts(
    candidate_google_fonts: Set[str],
    temp_dir: str,
    logger,
    variants_by_normalized_name: Optional[Dict[str, Set[str]]] = None,
) -> List[str]:
    del temp_dir, variants_by_normalized_name
    available_fonts = [
        family for family in candidate_google_fonts if get_static_font_url(family)
    ]
    logger.info(
        f"Resolved {len(available_fonts)} font(s) from the packaged catalog; "
        "browser assets do not require backend downloads"
    )
    return []


async def _persist_files_to_session(pairs: List[Tuple[str, str]]) -> List[str]:
    if not pairs:
        return []

    persisted_paths: List[str] = []

    async def _copy_pair(dest_path: str, src_path: str) -> str:
        await asyncio.to_thread(os.makedirs, os.path.dirname(dest_path), exist_ok=True)
        await asyncio.to_thread(shutil.copy2, src_path, dest_path)
        # copy2 keeps the source's restrictive mode (export screenshots are
        # 0640) but not its group, so the copy would be unreadable by the
        # proxy that serves /app_data in Docker. Give it the same group and
        # mode as other generated artifacts.
        await asyncio.to_thread(
            finalize_export_permissions, dest_path, [_app_data_directory()]
        )
        return dest_path

    results = await asyncio.gather(
        *[_copy_pair(dest_path, src_path) for dest_path, src_path in pairs]
    )
    persisted_paths.extend(results)
    return persisted_paths


def _public_urls_for_local_paths(paths: List[str]) -> List[str]:
    if not paths:
        return []

    app_data = _app_data_directory()
    urls: List[str] = []
    for path in paths:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(app_data))
        rel = rel.replace("\\", "/")
        urls.append(absolute_fastapi_asset_url(f"/app_data/{rel}"))
    return urls
