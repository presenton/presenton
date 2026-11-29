"""Pure helpers for deck.py: no network, no environment. Everything here is unit-tested."""

from __future__ import annotations

from typing import Any, Iterator

MAX_SLIDES = 50  # servers/fastapi/constants/presentation.py MAX_NUMBER_OF_SLIDES


def _layout_list(template: dict) -> list[dict]:
    layouts = template.get("layouts") or []
    if isinstance(layouts, dict):
        layouts = layouts.get("layouts") or []
    return [l for l in layouts if isinstance(l, dict)]


def _has_video_placeholder(node: Any) -> bool:
    if isinstance(node, dict):
        if node.get("video_placeholder") is True:
            return True
        return any(_has_video_placeholder(v) for v in node.values())
    if isinstance(node, list):
        return any(_has_video_placeholder(v) for v in node)
    return False


def layout_rows(template: dict) -> list[tuple[str, str, bool]]:
    """(layout id, description, has an avatar video slot) for every layout of a template."""
    return [
        (str(l.get("id", "")), " ".join(str(l.get("description") or "").split()), _has_video_placeholder(l))
        for l in _layout_list(template)
    ]


ASSET_KEYS = {"image_url", "image_prompt", "icon_url", "icon_query", "__image_url__", "__image_prompt__",
              "__icon_url__", "__icon_query__", "url", "prompt"}


def _text_leaves(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ASSET_KEYS or k.startswith("__"):
                continue
            yield from _text_leaves(v)
    elif isinstance(node, list):
        for v in node:
            yield from _text_leaves(v)
    elif isinstance(node, str) and node.strip():
        yield " ".join(node.split())


def first_text(content: Any, limit: int = 60) -> str:
    for text in _text_leaves(content):
        return text[:limit]
    return ""


def summarise_deck(deck: dict) -> list[str]:
    """Human-readable lines: a header, a theme line, then one line per slide in index order."""
    slides = sorted(deck.get("slides") or [], key=lambda s: s.get("index", 0))
    lines = [
        f'deck {deck.get("id")} "{deck.get("title") or ""}" source={deck.get("source") or "generated"} '
        f'slides={len(slides)}',
        f'theme: {"set" if deck.get("theme") else "none"}',
    ]
    for s in slides:
        text = first_text(s.get("content")).replace('"', "'")
        lines.append(f'{s.get("index", "?"):>2} {str(s.get("layout", "")):<34} "{text}"')
    return lines


# ------------------------------------------------------------------ generation

NO_INVENTED_NUMBERS = ("Use only the numbers, metrics, prices, dates and names given in the slide markdown; "
                       "never invent statistics or facts.")

GENERATE_REQUIRED = ("content", "template", "slides_markdown", "include_title_slide", "include_table_of_contents")
GENERATE_OPTIONAL = ("instructions", "tone", "verbosity", "language", "n_images", "n_videos", "web_search",
                     "files", "export_as")


def build_generate_body(spec: dict) -> dict:
    """Validate a generation spec and return the /presentation/generate/async body. Raises ValueError."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a JSON object")
    unknown = sorted(set(spec) - set(GENERATE_REQUIRED) - set(GENERATE_OPTIONAL))
    if unknown:
        raise ValueError(f"spec has unsupported keys: {', '.join(unknown)} "
                         "(template generation only; Smart mode is not supported)")
    for key in GENERATE_REQUIRED:
        if key not in spec:
            raise ValueError(f"spec must set {key} explicitly")
    for key in ("content", "template"):
        if not isinstance(spec[key], str) or not spec[key].strip():
            raise ValueError(f"spec {key} must be a non-empty string")
    for key in ("include_title_slide", "include_table_of_contents"):
        if not isinstance(spec[key], bool):
            raise ValueError(f"spec {key} must be true or false")
    md = spec["slides_markdown"]
    if not isinstance(md, list) or not all(isinstance(m, str) and m.strip() for m in md):
        raise ValueError("spec slides_markdown must be a list of non-empty markdown strings")
    if not 1 <= len(md) <= MAX_SLIDES:
        raise ValueError(f"spec slides_markdown must have 1..{MAX_SLIDES} slides, got {len(md)}")
    body = {k: spec[k] for k in GENERATE_REQUIRED}
    body.update({k: spec[k] for k in GENERATE_OPTIONAL if k in spec})
    body.setdefault("export_as", "pptx")
    instructions = (body.get("instructions") or "").strip()
    if NO_INVENTED_NUMBERS not in instructions:
        instructions = f"{instructions}\n\n{NO_INVENTED_NUMBERS}".strip()
    body["instructions"] = instructions
    return body


# ------------------------------------------------------------------ patches

IMAGE_URL_KEYS = ("image_url", "__image_url__")
IMAGE_PROMPT_KEYS = ("image_prompt", "__image_prompt__")
ICON_KEYS = ("icon_url", "__icon_url__")


def _is_image(value: Any) -> bool:
    return isinstance(value, dict) and any(k in value for k in IMAGE_URL_KEYS + IMAGE_PROMPT_KEYS) \
        and not any(k in value for k in ICON_KEYS) and value.get("is_icon") is not True


def _sorted_slides(deck: dict) -> list[dict]:
    return sorted(deck.get("slides") or [], key=lambda s: s.get("index", 0))


def _kind(value: Any) -> str:
    return "object" if isinstance(value, dict) else "list" if isinstance(value, list) else "value"


def _image_url_problem(patch: Any, current: Any, path: list[str], where: str) -> str | None:
    if (_is_image(current) or _is_image(patch)) and isinstance(patch, dict) \
            and not any(k in patch for k in IMAGE_URL_KEYS):
        return (f"{where}: {'.'.join(path)} is an image; include image_url "
                "(upload the file with deck.py upload)")
    return None


def _check_content(patch: Any, current: Any, path: list[str], allow_new_keys: bool, where: str,
                   errors: list[str]) -> None:
    """Mirror utils/dict_utils.py deep_update: dicts merge by key, lists merge item by item (so the
    length must not change), new keys keep only plain values, and a value never replaces an object."""
    dotted = ".".join(path)
    if _kind(patch) != _kind(current):
        errors.append(f"{where}: {dotted} is a {_kind(current)} in the slide but the patch gives a {_kind(patch)}")
        return
    problem = _image_url_problem(patch, current, path, where)
    if problem:
        errors.append(problem)
        return
    if isinstance(patch, list):
        if not patch:
            errors.append(f"{where}: {dotted} is an empty list, which /presentation/edit ignores; to remove "
                          "items replace the whole content with deck.py set-content")
        elif len(patch) != len(current):
            errors.append(f"{where}: {dotted} has {len(current)} item(s) in the slide but {len(patch)} in the patch. "
                          "/presentation/edit merges lists item by item, so a different count leaves stale items "
                          "or drops new ones. Keep the count, or replace the slide's whole content with "
                          "deck.py set-content")
        else:
            for i, (p, c) in enumerate(zip(patch, current)):
                if isinstance(p, (dict, list)) or isinstance(c, (dict, list)):
                    _check_content(p, c, path + [str(i)], allow_new_keys, where, errors)
        return
    if not isinstance(patch, dict):
        return
    for key, value in patch.items():
        key_path = path + [str(key)]
        if key not in current:
            if allow_new_keys and not isinstance(value, (dict, list)):
                continue
            if allow_new_keys:
                errors.append(f"{where}: new key {'.'.join(key_path)} holds a {_kind(value)}; /presentation/edit "
                              "drops new keys unless they hold a plain value")
                continue
            existing = ", ".join(sorted(map(str, current))) or "none"
            errors.append(f"{where}: content key {'.'.join(key_path)} is not in the slide's current content "
                          f"(existing keys here: {existing}); pass --allow-new-keys if that is intended")
            continue
        _check_content(value, current[key], key_path, allow_new_keys, where, errors)


def check_content_replace(current: Any, new: Any, path: list[str] | None = None) -> list[str]:
    """Problems with a full replacement of a slide's content (deck.py set-content): same keys as now
    (so the layout's fields are all filled and none is misspelled), lists may change length, and list
    items keep the shape of the current items."""
    path = path or []
    dotted = ".".join(path) or "content"
    errors: list[str] = []
    if _kind(new) != _kind(current):
        return [f"{dotted} is a {_kind(current)} in the slide but the new content gives a {_kind(new)}"]
    problem = _image_url_problem(new, current, path, "set-content")
    if problem:
        return [problem]
    if isinstance(new, dict):
        for key, value in new.items():
            if key not in current:
                existing = ", ".join(sorted(map(str, current))) or "none"
                errors.append(f"{'.'.join(path + [str(key)])} is not in the slide's current content "
                              f"(existing keys here: {existing})")
            else:
                errors += check_content_replace(current[key], value, path + [str(key)])
        for key in current:
            if key not in new and not str(key).startswith("__"):
                errors.append(f"{'.'.join(path + [str(key)])} is missing: every field of the layout needs a value "
                              "or its template sample text shows")
    elif isinstance(new, list) and current and isinstance(current[0], (dict, list)):
        for i, item in enumerate(new):
            errors += check_content_replace(current[0], item, path + [str(i)])
    return errors


def check_patch(deck: dict, patch: dict, allow_new_keys: bool = False) -> list[str]:
    """Problems that would make a /presentation/edit patch fail or silently do nothing."""
    if not isinstance(patch, dict) or not isinstance(patch.get("slides"), list):
        return ['patch must be {"slides": [{"index": N, "content": {...}}]}']
    by_index = {s.get("index"): s for s in _sorted_slides(deck)}
    span = f"0..{len(by_index) - 1}" if by_index else "none"
    errors: list[str] = []
    seen: set[int] = set()
    for item in patch["slides"]:
        if not isinstance(item, dict) or not isinstance(item.get("index"), int) \
                or not isinstance(item.get("content"), dict):
            errors.append(f"bad patch entry {item!r}: needs an int index and a content object")
            continue
        index = item["index"]
        if index in seen:
            errors.append(f"duplicate index {index} in patch: batch each slide's changes into one entry")
            continue
        seen.add(index)
        if index not in by_index:
            errors.append(f"slide index {index} does not exist (deck has {span})")
            continue
        _check_content(item["content"], by_index[index].get("content") or {}, [], allow_new_keys,
                       f"slide {index}", errors)
    return errors


def media_slide_indexes(audios: dict | None, videos: dict | None) -> set[int]:
    """Slide indexes that have narration audio or an avatar video."""
    found: set[int] = set()
    for payload, key in ((audios, "audios"), (videos, "videos")):
        for row in (payload or {}).get(key) or []:
            if isinstance(row, dict) and isinstance(row.get("slide_index"), int):
                found.add(row["slide_index"])
    return found


# ------------------------------------------------------------------ image slots

def _url_path(url: str) -> str:
    from urllib.parse import urlsplit
    return urlsplit(url).path if "://" in url else url.split("?", 1)[0]


def _walk_images(node: Any, path: list) -> Iterator[tuple[list, dict]]:
    if isinstance(node, dict):
        if _is_image(node):
            yield path, node
            return
        for k, v in node.items():
            yield from _walk_images(v, path + [k])
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk_images(v, path + [i])


def image_slots(deck: dict, render_report: dict | None) -> list[dict]:
    """Every non-icon image value in the deck's content, with its rendered box when a report is given."""
    rendered: dict[int, list[dict]] = {}
    for s in (render_report or {}).get("slides") or []:
        rendered[s.get("index")] = s.get("images") or []
    slots = []
    for slide in _sorted_slides(deck):
        index = slide.get("index")
        for path, value in _walk_images(slide.get("content") or {}, []):
            url = next((value[k] for k in IMAGE_URL_KEYS if isinstance(value.get(k), str)), "") or ""
            prompt = next((value[k] for k in IMAGE_PROMPT_KEYS if isinstance(value.get(k), str)), "") or ""
            box = None
            if url:
                want = _url_path(url)
                for img in rendered.get(index, []):
                    got = _url_path(str(img.get("src") or ""))
                    b = img.get("box")
                    if got and b and (got.endswith(want) or want.endswith(got)):
                        box = {"w": b.get("w"), "h": b.get("h")}
                        break
            slots.append({"index": index, "path": path, "url": url, "prompt": prompt, "box": box})
    return slots


# ------------------------------------------------------------------ slide lists

def _reindexed(slides: list[dict]) -> list[dict]:
    return [{**s, "index": i} for i, s in enumerate(slides)]


def slides_drop(deck: dict, indexes: list[int]) -> list[dict]:
    slides = _sorted_slides(deck)
    present = {s.get("index") for s in slides}
    missing = sorted(set(indexes) - present)
    if missing:
        raise ValueError(f"no slide at index {', '.join(map(str, missing))}")
    kept = [s for s in slides if s.get("index") not in set(indexes)]
    if not kept:
        raise ValueError("cannot drop every slide")
    return _reindexed(kept)


def slides_clone(deck: dict, index: int, after: int) -> list[dict]:
    import copy
    import uuid

    slides = _sorted_slides(deck)
    source = next((s for s in slides if s.get("index") == index), None)
    if source is None:
        raise ValueError(f"no slide at index {index}")
    if not -1 <= after < len(slides):
        raise ValueError(f"--after must be -1..{len(slides) - 1}")
    if len(slides) >= MAX_SLIDES:
        raise ValueError(f"deck already has {MAX_SLIDES} slides")
    clone = {k: copy.deepcopy(source.get(k)) for k in ("layout", "layout_group", "ui", "content", "properties")}
    clone.update({"id": str(uuid.uuid4()), "presentation": deck.get("id"), "speaker_note": "",
                  "html_content": None})
    position = next(i for i, s in enumerate(slides) if s.get("index") == after) + 1 if after >= 0 else 0
    return _reindexed(slides[:position] + [clone] + slides[position:])


def slides_with_rebuilt_ui(deck: dict, index: int, content: dict | None = None) -> list[dict]:
    """The deck's slides with slide `index` set to ui=None (and its content replaced when given).
    Sent through PATCH /presentation/update, then an empty POST /presentation/edit for that index
    makes the backend rebuild the slide's ui from its template layout and content."""
    import copy

    slides = copy.deepcopy(_sorted_slides(deck))
    target = next((s for s in slides if s.get("index") == index), None)
    if target is None:
        raise ValueError(f"no slide at index {index}")
    target["ui"] = None
    if content is not None:
        target["content"] = copy.deepcopy(content)
    return slides


def update_body(deck: dict, slides: list[dict]) -> dict:
    """PATCH /presentation/update body. theme is always sent: the endpoint nulls it when omitted."""
    return {"id": deck.get("id"), "title": deck.get("title"), "theme": deck.get("theme"), "slides": slides}


# ------------------------------------------------------------------ multipart

def multipart(files: dict) -> tuple[bytes, str]:
    """{field: path} -> (body, content type) for a multipart/form-data upload."""
    import mimetypes
    import uuid
    from pathlib import Path

    boundary = f"----slideshows-decks-{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for field, path in files.items():
        p = Path(path)
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{p.name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


# ------------------------------------------------------------------ assessment gate

SCORE_DIMS = ("message", "accuracy", "density", "visual", "layout_fit", "consistency")
DECK_DIMS = ("narrative", "audience_fit", "cta", "pacing", "redundancy")
PAID = {"generate", "slide-edit", "image-generate", "tts", "avatars", "video"}


def _score_problems(where: str, scores: Any, dims: tuple[str, ...], min_score: int) -> list[str]:
    scores = scores if isinstance(scores, dict) else {}
    problems = []
    for dim in dims:
        value = scores.get(dim)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            problems.append(f"{where}: missing score {dim}")
        elif value < min_score:
            problems.append(f"{where}: {dim} {value} < {min_score}")
    return problems


def gate(scorecard: dict, render_report: dict, min_score: int = 4) -> tuple[bool, list[str]]:
    """Deterministic stop rule for the fix loop. Any unsourced claim fails its slide outright."""
    reasons: list[str] = []
    scored: set[int] = set()
    for slide in (scorecard or {}).get("slides") or []:
        where = f"slide {slide.get('index')}"
        scored.add(slide.get("index"))
        claims = [c for c in slide.get("unsourced_claims") or [] if str(c).strip()]
        if claims:
            reasons.append(f"{where}: unsourced claims (hard gate): " + "; ".join(map(str, claims)))
        reasons += _score_problems(where, slide.get("scores"), SCORE_DIMS, min_score)
    reasons += _score_problems("deck", ((scorecard or {}).get("deck") or {}).get("scores"), DECK_DIMS, min_score)
    for slide in (render_report or {}).get("slides") or []:
        if slide.get("index") not in scored:
            reasons.append(f"slide {slide.get('index')}: not scored by the reviewer")
    measured = int((render_report or {}).get("issues_total") or 0)
    if measured:
        reasons.append(f"render: {measured} measured issue(s) (overflow, broken image, text over presenter...)")
    return not reasons, reasons
