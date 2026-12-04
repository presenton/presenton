"""Put back PowerPoint features the pptx-to-json converter drops.

The converter (presentation-export) turns shapes it does not know into rectangles, ignores
shape style references (``p:style``), drops arrowheads whose line width comes from the theme,
straightens elbow connectors, skips inherited text insets and anchors, and keeps symbol-font
characters as private-use code points.

This pass reads the PPTX XML next to the converter output and fills in what was left out, using
only element fields the template-v2 model, the renderer and the slide editor already support.
Every fix has a strict precondition and only fills gaps, and any error leaves the slide as the
converter made it. Only the deck import calls it (not template import).
"""

from __future__ import annotations

import colorsys
import copy
import logging
import math
import os
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from lxml import etree

LOGGER = logging.getLogger(__name__)

_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"a": _A, "p": _P, "r": _R}

_TOLERANCE = 1.0
_SLIDE_ID = re.compile(r"^slide_(\d+)$")
# OOXML defaults for a:bodyPr insets (EMU): 0.1" left/right, 0.05" top/bottom.
_DEFAULT_INSETS = (91440, 45720, 91440, 45720)
_ANCHORS = {"ctr": "middle", "b": "bottom"}
_MARKERS = {
    "triangle": "triangle",
    "stealth": "stealth",
    "arrow": "arrow",
    "oval": "circle",
    "diamond": "diamond",
}


# --------------------------------------------------------------------------------------------
# Package and theme


class _Package:
    def __init__(self, archive: zipfile.ZipFile):
        self._archive = archive
        self._xml: dict[str, Any] = {}

    def xml(self, part: str):
        if part not in self._xml:
            self._xml[part] = etree.fromstring(self._archive.read(part))
        return self._xml[part]

    def rels(self, part: str) -> dict[str, tuple[str, str]]:
        folder, name = posixpath.split(part)
        rels_part = posixpath.join(folder, "_rels", name + ".rels")
        try:
            root = self.xml(rels_part)
        except KeyError:
            return {}
        out: dict[str, tuple[str, str]] = {}
        for rel in root.findall(f"{{{_PKG_REL}}}Relationship"):
            if rel.get("TargetMode") == "External":
                continue
            target = posixpath.normpath(posixpath.join(folder, rel.get("Target", "")))
            out[rel.get("Id", "")] = (rel.get("Type", ""), target)
        return out

    def related(self, part: str, kind: str) -> Optional[str]:
        for rel_type, target in self.rels(part).values():
            if rel_type.endswith("/" + kind):
                return target
        return None


@dataclass
class _Theme:
    colors: dict[str, str]
    clr_map: dict[str, str]
    line_widths: list[Optional[int]]

    def scheme(self, name: str) -> Optional[str]:
        return self.colors.get(self.clr_map.get(name, name))


def _load_theme(package: _Package, master_part: str) -> _Theme:
    master = package.xml(master_part)
    clr_map_el = master.find("p:clrMap", NS)
    clr_map = dict(clr_map_el.attrib) if clr_map_el is not None else {}
    colors: dict[str, str] = {}
    widths: list[Optional[int]] = []
    theme_part = package.related(master_part, "theme")
    if theme_part:
        theme = package.xml(theme_part)
        scheme = theme.find(".//a:clrScheme", NS)
        for child in scheme if scheme is not None else []:
            name = etree.QName(child).localname
            srgb = child.find("a:srgbClr", NS)
            sys_clr = child.find("a:sysClr", NS)
            if srgb is not None and srgb.get("val"):
                colors[name] = srgb.get("val").upper()
            elif sys_clr is not None and sys_clr.get("lastClr"):
                colors[name] = sys_clr.get("lastClr").upper()
        for line in theme.findall(".//a:fmtScheme/a:lnStyleLst/a:ln", NS):
            width = line.get("w")
            widths.append(int(width) if width and width.isdigit() else None)
    return _Theme(colors=colors, clr_map=clr_map, line_widths=widths)


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c: float) -> float:
    c = min(1.0, max(0.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _apply_modifiers(hex_color: str, color_el) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    for mod in color_el:
        name = etree.QName(mod).localname
        try:
            val = int(mod.get("val", "0")) / 100000
        except ValueError:
            continue
        if name == "shade":
            r, g, b = (_gamma(_linear(c) * val) for c in (r, g, b))
        elif name == "tint":
            r, g, b = (_gamma(_linear(c) * val + (1 - val)) for c in (r, g, b))
        elif name in ("lumMod", "lumOff"):
            h, light, s = colorsys.rgb_to_hls(r, g, b)
            light = light * val if name == "lumMod" else light + val
            r, g, b = colorsys.hls_to_rgb(h, min(1.0, max(0.0, light)), s)
    return "#" + "".join(f"{round(min(1.0, max(0.0, c)) * 255):02X}" for c in (r, g, b))


def _color(parent, theme: _Theme) -> Optional[str]:
    """The colour of the first colour child of `parent` (srgbClr, schemeClr or sysClr)."""
    if parent is None:
        return None
    for child in parent:
        name = etree.QName(child).localname
        base = None
        if name == "srgbClr":
            base = (child.get("val") or "").upper()
        elif name == "schemeClr":
            base = theme.scheme(child.get("val", ""))
        elif name == "sysClr":
            base = (child.get("lastClr") or "").upper()
        if base and re.fullmatch(r"[0-9A-F]{6}", base):
            return _apply_modifiers(base, child)
        if name in ("srgbClr", "schemeClr", "sysClr", "prstClr", "hslClr", "scrgbClr"):
            return None
    return None


# --------------------------------------------------------------------------------------------
# Shapes


@dataclass
class _Shape:
    el: Any
    name: str
    chain: list  # the shape, then the layout and master placeholders it inherits from
    box: Optional[tuple[float, float, float, float]]  # px, unrotated
    rot: float
    flip_h: bool
    flip_v: bool
    prst: Optional[str]
    theme: _Theme
    used: bool = field(default=False)
    styles: Optional["_TextStyles"] = None


def _xfrm(el):
    return el.find("p:spPr/a:xfrm", NS)


def _ph(el):
    return el.find("./*/p:nvPr/p:ph", NS)


def _ph_kind(ph) -> str:
    kind = ph.get("type", "obj")
    if kind in ("ctrTitle", "title"):
        return "title"
    if kind in ("obj", "body", "subTitle", "tbl", "chart", "dgm", "media", "clipArt", "pic"):
        return "body"
    return kind


def _find_placeholder(tree, ph, by_idx: bool):
    if tree is None:
        return None
    candidates = tree.findall(".//p:cSld/p:spTree/p:sp", NS)
    if by_idx and ph.get("idx") is not None:
        for sp in candidates:
            other = _ph(sp)
            if other is not None and other.get("idx") == ph.get("idx"):
                return sp
    for sp in candidates:
        other = _ph(sp)
        if other is not None and _ph_kind(other) == _ph_kind(ph):
            return sp
    return None


def _shapes(
    package: _Package, tree, level_chain: list, theme: _Theme, scale: float
) -> list[_Shape]:
    """Top-level sp / cxnSp / pic shapes of one part. Group contents are left alone."""
    out: list[_Shape] = []
    sp_tree = tree.find("p:cSld/p:spTree", NS)
    if sp_tree is None:
        return out
    for el in sp_tree:
        if etree.QName(el).localname not in ("sp", "cxnSp", "pic"):
            continue
        c_nv = el.find("./*/p:cNvPr", NS)
        name = c_nv.get("name", "") if c_nv is not None else ""
        chain = [el]
        ph = _ph(el)
        if ph is not None:
            for i, parent_tree in enumerate(level_chain):
                parent = _find_placeholder(parent_tree, ph, by_idx=i == 0)
                if parent is not None:
                    chain.append(parent)
        box = None
        rot, flip_h, flip_v = 0.0, False, False
        for link in chain:
            xfrm = _xfrm(link)
            off = xfrm.find("a:off", NS) if xfrm is not None else None
            ext = xfrm.find("a:ext", NS) if xfrm is not None else None
            if off is not None and ext is not None:
                box = (
                    int(off.get("x", 0)) * scale,
                    int(off.get("y", 0)) * scale,
                    int(ext.get("cx", 0)) * scale,
                    int(ext.get("cy", 0)) * scale,
                )
                rot = int(xfrm.get("rot", 0)) / 60000
                flip_h = xfrm.get("flipH") in ("1", "true")
                flip_v = xfrm.get("flipV") in ("1", "true")
                break
        geom = el.find("p:spPr/a:prstGeom", NS)
        out.append(
            _Shape(
                el=el,
                name=name,
                chain=chain,
                box=box,
                rot=rot,
                flip_h=flip_h,
                flip_v=flip_v,
                prst=geom.get("prst") if geom is not None else None,
                theme=theme,
            )
        )
    return out


# --------------------------------------------------------------------------------------------
# Element geometry helpers


def _num(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _element_box(element: dict) -> Optional[tuple[float, float, float, float]]:
    points = element.get("points")
    if isinstance(points, list) and points:
        xs = [_num(p.get("x")) for p in points if isinstance(p, dict)]
        ys = [_num(p.get("y")) for p in points if isinstance(p, dict)]
        if not xs or None in xs or None in ys or len(xs) != len(points):
            return None
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    position, size = element.get("position"), element.get("size")
    if not isinstance(position, dict) or not isinstance(size, dict):
        return None
    values = [_num(position.get("x")), _num(position.get("y")), _num(size.get("width")), _num(size.get("height"))]
    return None if None in values else tuple(values)  # type: ignore[return-value]


def _same_box(a, b, tolerance: float = _TOLERANCE) -> bool:
    return a is not None and b is not None and all(abs(x - y) <= tolerance for x, y in zip(a, b))


def _box_distance(a, b) -> float:
    if a is None or b is None:
        return math.inf
    return sum(abs(x - y) for x, y in zip(a, b))


def _transform(points, w: float, h: float, shape: _Shape, x0: float, y0: float):
    """Flip within the w×h box, rotate about its centre, then move to (x0, y0)."""
    cx, cy = w / 2, h / 2
    angle = math.radians(shape.rot)
    cos, sin = math.cos(angle), math.sin(angle)
    out = []
    for x, y in points:
        if shape.flip_h:
            x = w - x
        if shape.flip_v:
            y = h - y
        dx, dy = x - cx, y - cy
        out.append(
            {
                "x": round(x0 + cx + dx * cos - dy * sin, 2),
                "y": round(y0 + cy + dx * sin + dy * cos, 2),
            }
        )
    return out


# --------------------------------------------------------------------------------------------
# Preset geometry (ECMA-376 presetShapeDefinitions, default adjust values)


def _adjust(shape: _Shape, name: str, default: float) -> float:
    for gd in shape.el.findall("p:spPr/a:prstGeom/a:avLst/a:gd", NS):
        if gd.get("name") == name:
            match = re.fullmatch(r"val\s+(-?\d+)", gd.get("fmla", ""))
            if match:
                return float(match.group(1))
    return default


def _pin(lo: float, value: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _right_arrow(w, h, s):
    ss = min(w, h)
    a1 = _pin(0, _adjust(s, "adj1", 50000), 100000)
    a2 = _pin(0, _adjust(s, "adj2", 50000), 100000 * w / ss)
    x1 = w - ss * a2 / 100000
    dy = h * a1 / 200000
    y1, y2 = h / 2 - dy, h / 2 + dy
    return [(0, y1), (x1, y1), (x1, 0), (w, h / 2), (x1, h), (x1, y2), (0, y2)]


def _down_arrow(w, h, s):
    ss = min(w, h)
    a1 = _pin(0, _adjust(s, "adj1", 50000), 100000)
    a2 = _pin(0, _adjust(s, "adj2", 50000), 100000 * h / ss)
    y1 = h - ss * a2 / 100000
    dx = w * a1 / 200000
    x1, x2 = w / 2 - dx, w / 2 + dx
    return [(x1, 0), (x2, 0), (x2, y1), (w, y1), (w / 2, h), (0, y1), (x1, y1)]


def _mirror_x(points, w):
    return [(w - x, y) for x, y in points]


def _mirror_y(points, h):
    return [(x, h - y) for x, y in points]


def _left_right_arrow(w, h, s):
    ss = min(w, h)
    a1 = _pin(0, _adjust(s, "adj1", 50000), 100000)
    a2 = _pin(0, _adjust(s, "adj2", 50000), 50000 * w / ss)
    x2 = ss * a2 / 100000
    x3 = w - x2
    dy = h * a1 / 200000
    y1, y2 = h / 2 - dy, h / 2 + dy
    return [(0, h / 2), (x2, 0), (x2, y1), (x3, y1), (x3, 0), (w, h / 2), (x3, h), (x3, y2), (x2, y2), (x2, h)]


def _up_down_arrow(w, h, s):
    ss = min(w, h)
    a1 = _pin(0, _adjust(s, "adj1", 50000), 100000)
    a2 = _pin(0, _adjust(s, "adj2", 50000), 50000 * h / ss)
    y2 = ss * a2 / 100000
    y3 = h - y2
    dx = w * a1 / 200000
    x1, x2 = w / 2 - dx, w / 2 + dx
    return [(w / 2, 0), (w, y2), (x2, y2), (x2, y3), (w, y3), (w / 2, h), (0, y3), (x1, y3), (x1, y2), (0, y2)]


def _plus(w, h, s):
    ss = min(w, h)
    a = _pin(0, _adjust(s, "adj", 25000), 50000)
    x1 = ss * a / 100000
    x2, y2 = w - x1, h - x1
    return [(0, x1), (x1, x1), (x1, 0), (x2, 0), (x2, x1), (w, x1), (w, y2), (x2, y2), (x2, h), (x1, h), (x1, y2), (0, y2)]


def _math_multiply(w, h, s):
    ss = min(w, h)
    a1 = _pin(0, _adjust(s, "adj1", 23520), 51965)
    th = ss * a1 / 100000
    angle = math.atan2(h, w)
    sa, ca, ta = math.sin(angle), math.cos(angle), math.tan(angle)
    dl = math.hypot(w, h)
    rw = dl * 51965 / 100000
    lm = dl - rw
    xm, ym = ca * lm / 2, sa * lm / 2
    dxam, dyam = sa * th / 2, ca * th / 2
    xa, ya = xm - dxam, ym + dyam
    xb, yb = xm + dxam, ym - dyam
    yc = (w / 2 - xb) * ta + yb
    xd, xe = w - xb, w - xa
    xfe = (h / 2 - ya) / ta
    xf, xl = xe - xfe, xa + xfe
    yg, yh, yi = h - ya, h - yb, h - yc
    return [(xa, ya), (xb, yb), (w / 2, yc), (xd, yb), (xe, ya), (xf, h / 2), (xe, yg), (xd, yh), (w / 2, yi), (xb, yh), (xa, yg), (xl, h / 2)]


def _star(points: int, default_adj: float, h_factor: float = 1.0, v_factor: float = 1.0):
    def build(w, h, s):
        a = _pin(0, _adjust(s, "adj", default_adj), 50000)
        rx, ry = w / 2 * h_factor, h / 2 * v_factor
        cy = h / 2 * v_factor
        out = []
        for i in range(points * 2):
            angle = math.radians(-90 + i * 180 / points)
            k = 1.0 if i % 2 == 0 else a / 50000
            out.append((w / 2 + rx * k * math.cos(angle), cy + ry * k * math.sin(angle)))
        return out

    return build


_POLYGONS: dict[str, Callable] = {
    "rightArrow": _right_arrow,
    "leftArrow": lambda w, h, s: _mirror_x(_right_arrow(w, h, s), w),
    "downArrow": _down_arrow,
    "upArrow": lambda w, h, s: _mirror_y(_down_arrow(w, h, s), h),
    "leftRightArrow": _left_right_arrow,
    "upDownArrow": _up_down_arrow,
    "plus": _plus,
    "mathMultiply": _math_multiply,
    "star4": _star(4, 12500),
    "star5": _star(5, 19098, 1.05146, 1.10557),
}


def _corner_radius(shape: _Shape, w: float, h: float) -> Optional[float]:
    ss = min(w, h)
    if shape.prst == "roundRect":
        return ss * _pin(0, _adjust(shape, "adj", 16667), 50000) / 100000
    if shape.prst == "flowChartAlternateProcess":
        return ss / 6
    return None


def _elbow_path(shape: _Shape, w: float, h: float):
    if shape.prst == "bentConnector2":
        return [(0, 0), (w, 0), (w, h)]
    if shape.prst == "bentConnector3":
        x1 = w * _adjust(shape, "adj1", 50000) / 100000
        return [(0, 0), (x1, 0), (x1, h), (w, h)]
    return None


# --------------------------------------------------------------------------------------------
# Fixes


def _fix_geometry(element: dict, shape: _Shape) -> None:
    """Rectangles that stand in for a preset shape get the preset's outline."""
    points = element.get("points")
    if (
        element.get("closed") is False
        or element.get("shape") == "ellipse"
        or not isinstance(points, list)
        or len(points) != 4
        or element.get("corner_radii")
        or element.get("curve")
        or abs(shape.rot) > 0.01
    ):
        return
    box = _element_box(element)
    if box is None or box[2] <= 0 or box[3] <= 0:
        return
    x0, y0, w, h = box
    radius = _corner_radius(shape, w, h)
    if radius is not None:
        if radius > 0:
            element["corner_radii"] = [round(radius, 2)] * 4
        return
    build = _POLYGONS.get(shape.prst or "")
    if build is None:
        return
    element["points"] = _transform(build(w, h, shape), w, h, shape, x0, y0)
    element["shape"] = "polygon"


def _fix_elbow(element: dict, shape: _Shape) -> None:
    points = element.get("points")
    if element.get("closed") is not False or not isinstance(points, list) or len(points) != 2:
        return
    if shape.box is None:
        return
    x0, y0, w, h = shape.box
    path = _elbow_path(shape, w, h)
    if path is None:
        return
    new_points = _transform(path, w, h, shape, x0, y0)
    ends = [(p["x"], p["y"]) for p in (new_points[0], new_points[-1])]
    old = [(_num(p.get("x")), _num(p.get("y"))) for p in points]
    # Only when the converter's straight line joins the same two ends.
    same = lambda p, q: abs(p[0] - q[0]) <= 2 and abs(p[1] - q[1]) <= 2  # noqa: E731
    if same(ends[0], old[0]) and same(ends[1], old[1]):
        element["points"] = new_points
    elif same(ends[0], old[1]) and same(ends[1], old[0]):
        element["points"] = list(reversed(new_points))


def _line_props(shape: _Shape):
    """(explicit a:ln, style colour, style width EMU) for the shape's outline."""
    line = shape.el.find("p:spPr/a:ln", NS)
    ln_ref = shape.el.find("p:style/a:lnRef", NS)
    idx = int(ln_ref.get("idx", "0")) if ln_ref is not None and ln_ref.get("idx", "").isdigit() else 0
    color = _color(ln_ref, shape.theme) if idx > 0 else None
    widths = shape.theme.line_widths
    width = widths[idx - 1] if 0 < idx <= len(widths) else None
    return line, idx, color, width


def _fix_line_style(element: dict, shape: _Shape, scale: float) -> None:
    line, idx, style_color, style_width = _line_props(shape)
    if idx == 0:
        return
    if line is not None and line.find("a:noFill", NS) is not None:
        return
    if line is not None and (line.find("a:gradFill", NS) is not None or line.find("a:pattFill", NS) is not None):
        return
    explicit_color = line is not None and line.find("a:solidFill", NS) is not None
    explicit_width = line is not None and line.get("w") is not None
    stroke = element.get("stroke")
    if not isinstance(stroke, dict):
        if explicit_color or explicit_width or style_color is None or style_width is None:
            return
        element["stroke"] = {"color": style_color, "width": round(style_width * scale, 2)}
        return
    stroke = dict(stroke)
    if not explicit_color and style_color is not None:
        stroke["color"] = style_color
    if not explicit_width and style_width is not None:
        stroke["width"] = round(style_width * scale, 2)
    element["stroke"] = stroke


def _fix_markers(element: dict, shape: _Shape) -> None:
    if element.get("closed") is not False:
        return
    stroke = element.get("stroke") if isinstance(element.get("stroke"), dict) else {}
    if any(element.get(k) or stroke.get(k) for k in ("start_marker", "end_marker")):
        return
    line = shape.el.find("p:spPr/a:ln", NS)
    if line is None:
        return
    head = line.find("a:headEnd", NS)
    tail = line.find("a:tailEnd", NS)
    start = _MARKERS.get(head.get("type", "")) if head is not None else None
    end = _MARKERS.get(tail.get("type", "")) if tail is not None else None
    if not start and not end:
        return
    points = element.get("points")
    if shape.box is not None and isinstance(points, list) and len(points) >= 2:
        x0, y0, w, h = shape.box
        path_start, path_end = _transform([(0, 0), (w, h)], w, h, shape, x0, y0)
        first = (_num(points[0].get("x")) or 0, _num(points[0].get("y")) or 0)
        d_start = math.dist(first, (path_start["x"], path_start["y"]))
        d_end = math.dist(first, (path_end["x"], path_end["y"]))
        if d_end < d_start:
            start, end = end, start
    if start:
        element["start_marker"] = start
    if end:
        element["end_marker"] = end


def _has_explicit_text_color(shape: _Shape) -> bool:
    body = shape.el.find("p:txBody", NS)
    if body is None:
        return True
    for tag in ("a:rPr", "a:defRPr"):
        for props in body.iter(f"{{{_A}}}{tag[2:]}"):
            if any(
                props.find(f"a:{kind}", NS) is not None
                for kind in ("solidFill", "gradFill", "pattFill", "noFill")
            ):
                return True
    return False


def _text_runs(element: dict):
    for run in element.get("runs") or []:
        if isinstance(run, dict) and run.get("type") in (None, "text"):
            yield run


def _fix_text_color(element: dict, shape: _Shape) -> None:
    font_ref = shape.el.find("p:style/a:fontRef", NS)
    color = _color(font_ref, shape.theme)
    if color is None or _has_explicit_text_color(shape):
        return
    font = dict(element.get("font") or {})
    font["color"] = color
    element["font"] = font
    runs = []
    for run in element.get("runs") or []:
        if isinstance(run, dict) and run.get("type") in (None, "text"):
            run = {**run, "font": {**(run.get("font") or {}), "color": color}}
        runs.append(run)
    element["runs"] = runs


def _body_attr(shape: _Shape, attr: str) -> Optional[str]:
    for link in shape.chain:
        body_pr = link.find("p:txBody/a:bodyPr", NS)
        if body_pr is not None and body_pr.get(attr) is not None:
            return body_pr.get(attr)
    return None


def _autofit(shape: _Shape):
    """The a:normAutofit (shrink text on overflow) that applies to the shape, if any."""
    for link in shape.chain:
        body_pr = link.find("p:txBody/a:bodyPr", NS)
        if body_pr is None:
            continue
        fit = body_pr.find("a:normAutofit", NS)
        if fit is not None:
            return fit
        if body_pr.find("a:spAutoFit", NS) is not None or body_pr.find("a:noAutofit", NS) is not None:
            return None
    return None


def _scaled_font(font: Any, font_scale: float, line_scale: float) -> Any:
    if not isinstance(font, dict):
        return font
    font = dict(font)
    if _num(font.get("size")) is not None:
        font["size"] = round(font["size"] * font_scale, 2)
    if _num(font.get("line_height")) is not None:
        font["line_height"] = round(font["line_height"] * line_scale, 3)
    return font


def _apply_autofit(element: dict, fit) -> None:
    """PowerPoint stores the shrink it applied; the converter ignores it."""
    try:
        font_scale = int(fit.get("fontScale", "100000")) / 100000
        line_scale = 1 - int(fit.get("lnSpcReduction", "0")) / 100000
    except ValueError:
        return
    if not (0 < font_scale < 1 or 0 < line_scale < 1):
        return
    element["font"] = _scaled_font(element.get("font"), font_scale, line_scale)
    element["runs"] = [
        {**run, "font": _scaled_font(run.get("font"), font_scale, line_scale)}
        if isinstance(run, dict) and isinstance(run.get("font"), dict)
        else run
        for run in element.get("runs") or []
    ]


def _likely_fits(element: dict, height: float) -> bool:
    """Generous estimate (wide glyphs) that the text fits `height`.

    Used before anchoring text to the middle or bottom: overflowing text then grows upwards,
    off the slide, where top-anchored text would only spill downwards.
    """
    box = _element_box(element)
    if box is None or box[2] <= 0:
        return False
    width = box[2]
    base = element.get("font") if isinstance(element.get("font"), dict) else {}
    lines, total = [[0.0, 0.0]], 0.0  # per line: [text width, tallest size]
    for run in element.get("runs") or []:
        if not isinstance(run, dict):
            continue
        font = {**base, **(run.get("font") or {})}
        size = _num(font.get("size")) or 18.0
        for i, part in enumerate(str(run.get("text") or "").split("\n")):
            if i:
                lines.append([0.0, 0.0])
            lines[-1][0] += len(part) * size * 0.52
            lines[-1][1] = max(lines[-1][1], size)
    # The renderer's line box never gets shorter than the element's own font size allows.
    line_height = _num(base.get("line_height")) or 1.2
    base_size = _num(base.get("size")) or 0.0
    for text_width, size in lines:
        size = max(size, base_size) or 18.0
        total += max(1, math.ceil(text_width / width)) * size * line_height
    return total <= height


def _fix_insets(element: dict, shape: _Shape, scale: float) -> None:
    # Insets the converter applied leave the text box inside the shape box: then skip.
    box = _element_box(element)
    if abs(shape.rot) > 0.01 or not _same_box(box, shape.box):
        return
    insets = []
    for attr, default in zip(("lIns", "tIns", "rIns", "bIns"), _DEFAULT_INSETS):
        raw = _body_attr(shape, attr)
        insets.append((int(raw) if raw and raw.lstrip("-").isdigit() else default) * scale)
    left, top, right, bottom = insets
    x, y, w, h = box
    if not any(insets) or w - left - right < 4 or h - top - bottom < 4:
        return
    element["position"] = {"x": round(x + left, 2), "y": round(y + top, 2)}
    element["size"] = {"width": round(w - left - right, 2), "height": round(h - top - bottom, 2)}


def _fix_text_box(element: dict, shape: _Shape, scale: float) -> None:
    if shape.el.find("p:txBody", NS) is None:
        return
    fit = _autofit(shape)
    if fit is not None:
        _apply_autofit(element, fit)
    _fix_insets(element, shape, scale)

    alignment = element.get("alignment") if isinstance(element.get("alignment"), dict) else {}
    anchor = _ANCHORS.get(_body_attr(shape, "anchor") or "t")
    if not anchor or alignment.get("vertical"):
        return
    # A box PowerPoint had to shrink is full. Text set in a substitute font can run longer, and
    # a middle or bottom anchor would then push it off the slide: such boxes stay top-anchored.
    if fit is not None and fit.get("fontScale") is not None:
        return
    box = _element_box(element)
    if box is None or not _likely_fits(element, box[3]):
        return
    element["alignment"] = {**alignment, "vertical": anchor}


_SYMBOL_FONTS: dict[str, dict[int, str]] = {
    "wingdings": {
        0x46: "☞", 0x4A: "☺", 0x4C: "☹", 0x6C: "●", 0x6E: "■", 0x6F: "□", 0x71: "❑",
        0x75: "◆", 0x76: "❖", 0xA7: "▪", 0xA8: "◻", 0xD8: "➢", 0xDF: "←", 0xE0: "→",
        0xE1: "↑", 0xE2: "↓", 0xE8: "➔", 0xEF: "⇦", 0xF0: "⇨", 0xF1: "⇧", 0xF2: "⇩",
        0xFB: "✗", 0xFC: "✓", 0xFD: "☒", 0xFE: "☑",
    },
    "symbol": {
        0xA3: "≤", 0xA5: "∞", 0xAB: "↔", 0xAC: "←", 0xAD: "↑", 0xAE: "→", 0xAF: "↓",
        0xB0: "°", 0xB1: "±", 0xB3: "≥", 0xB4: "×", 0xB7: "•", 0xB8: "÷", 0xB9: "≠",
        0xBB: "≈", 0xD6: "√", 0xDB: "⇔", 0xDC: "⇐", 0xDE: "⇒", 0xE5: "∑", 0xF2: "∫",
        0x44: "Δ", 0x46: "Φ", 0x47: "Γ", 0x4C: "Λ", 0x50: "Π", 0x51: "Θ", 0x53: "Σ",
        0x57: "Ω", 0x58: "Ξ", 0x59: "Ψ",
        **{0x61 + i: ch for i, ch in enumerate("αβχδεφγηιϕκλμνοπθρστυϖωξψζ")},
    },
}


def _symbol_map(shape: _Shape) -> dict[str, str]:
    """Private-use characters in this shape's runs → Unicode, by the run's symbol font."""
    out: dict[str, str] = {}
    for run in shape.el.iterfind(".//p:txBody/a:p/a:r", NS):
        props = run.find("a:rPr", NS)
        font_el = None
        if props is not None:
            font_el = props.find("a:sym", NS)
            if font_el is None:
                font_el = props.find("a:latin", NS)
        font = (font_el.get("typeface", "") if font_el is not None else "").strip().lower()
        table = _SYMBOL_FONTS.get(font)
        if table is None:
            continue
        for ch in run.findtext("a:t", default="", namespaces=NS):
            code = ord(ch)
            if 0xF020 <= code <= 0xF0FF and (code - 0xF000) in table:
                out.setdefault(ch, table[code - 0xF000])
    return out


def _fix_symbols(element: dict, shape: _Shape) -> None:
    mapping = _symbol_map(shape)
    if not mapping:
        return
    pattern = re.compile("|".join(re.escape(ch) for ch in mapping))
    runs = []
    for run in element.get("runs") or []:
        if isinstance(run, dict) and run.get("type") in (None, "text") and isinstance(run.get("text"), str):
            run = {**run, "text": pattern.sub(lambda m: mapping[m.group(0)], run["text"])}
        runs.append(run)
    element["runs"] = runs


# --------------------------------------------------------------------------------------------
# Paragraphs: alignment, spacing, indent and bullets per paragraph (Text.paragraphs)


@dataclass
class _TextStyles:
    """Master text styles and the presentation default, the end of PowerPoint's lookup chain."""

    title: Any
    body: Any
    other: Any
    default: Any
    # Theme object defaults (a:objectDefaults): shapes (spDef) and text boxes (txDef).
    shape_default: Any = None
    textbox_default: Any = None


_ALIGN = {"l": "left", "ctr": "center", "r": "right", "just": "justify", "dist": "justify",
          "justLow": "justify", "thaiDist": "justify"}
_AUTONUM = {
    "arabicPeriod": "arabic-period", "arabicParenR": "arabic-paren", "arabicParenBoth": "arabic-paren",
    "alphaLcPeriod": "alpha-lower-period", "alphaUcPeriod": "alpha-upper-period",
    "alphaLcParenR": "alpha-lower-period", "alphaUcParenR": "alpha-upper-period",
    "romanLcPeriod": "roman-lower-period", "romanUcPeriod": "roman-upper-period",
}
_BULLET_KINDS = ("buNone", "buChar", "buAutoNum", "buBlip")


def _theme_text_defaults(package: _Package, master_part: str) -> dict:
    theme_part = package.related(master_part, "theme")
    if not theme_part:
        return {}
    defaults = package.xml(theme_part).find("a:objectDefaults", NS)
    if defaults is None:
        return {}
    return {
        "shape_default": defaults.find("a:spDef/a:lstStyle", NS),
        "textbox_default": defaults.find("a:txDef/a:lstStyle", NS),
    }


def _level_sources(shape: _Shape, paragraph, level: int) -> list:
    """pPr-like elements for one paragraph, nearest first."""
    tag = f"a:lvl{level + 1}pPr"
    sources = []
    own = paragraph.find("a:pPr", NS)
    if own is not None:
        sources.append(own)
    for link in shape.chain:
        found = link.find(f"p:txBody/a:lstStyle/{tag}", NS)
        if found is not None:
            sources.append(found)
    styles = shape.styles
    if styles is not None:
        ph = _ph(shape.el)
        kind = _ph_kind(ph) if ph is not None else None
        if kind == "title":
            ends = [styles.title]
        elif kind == "body":
            ends = [styles.body]
        elif kind is not None:
            ends = [styles.other]
        else:
            sp_props = shape.el.find("p:nvSpPr/p:cNvSpPr", NS)
            textbox = sp_props is not None and sp_props.get("txBox") in ("1", "true")
            theme_default = styles.textbox_default if textbox else styles.shape_default
            ends = [theme_default, styles.default, styles.other]
        for end in ends:
            found = end.find(tag, NS) if end is not None else None
            if found is not None:
                sources.append(found)
    return sources


def _first_attr(sources: list, attr: str) -> Optional[str]:
    for source in sources:
        if source.get(attr) is not None:
            return source.get(attr)
    return None


def _first_child(sources: list, names: tuple[str, ...]):
    for source in sources:
        for name in names:
            found = source.find(f"a:{name}", NS)
            if found is not None:
                return found
    return None


def _emu_attr(sources: list, attr: str, scale: float) -> Optional[float]:
    raw = _first_attr(sources, attr)
    try:
        return round(int(raw) * scale, 2) if raw is not None else None
    except ValueError:
        return None


def _spacing(sources: list, name: str, font_px: float, scale: float) -> Optional[float]:
    spacing = _first_child(sources, (name,))
    if spacing is None:
        return None
    pts = spacing.find("a:spcPts", NS)
    pct = spacing.find("a:spcPct", NS)
    try:
        if pts is not None:
            return round(int(pts.get("val", "0")) / 100 * 12700 * scale, 2)
        if pct is not None:
            return round(int(pct.get("val", "0")) / 100000 * font_px * 1.2, 2)
    except ValueError:
        return None
    return None


def _bullet_glyph(char: str, font: Optional[str]) -> str:
    table = _SYMBOL_FONTS.get((font or "").strip().lower())
    if table is None:
        return char
    code = ord(char[0]) if char else 0
    code = code - 0xF000 if 0xF000 <= code <= 0xF0FF else code
    return table.get(code, "•")


def _bullet(sources: list, theme: _Theme) -> Optional[dict]:
    kind = _first_child(sources, _BULLET_KINDS)
    if kind is None:
        return None
    name = etree.QName(kind).localname
    bullet: dict[str, Any] = {}
    if name == "buChar":
        font_el = _first_child(sources, ("buFont",))
        font = font_el.get("typeface") if font_el is not None else None
        char = kind.get("char", "•") or "•"
        bullet["char"] = _bullet_glyph(char, font)
        if font and font.strip().lower() not in _SYMBOL_FONTS:
            bullet["font_family"] = font
    elif name == "buAutoNum":
        bullet["number"] = _AUTONUM.get(kind.get("type", ""), "arabic-period")
        start = kind.get("startAt")
        if start and start.isdigit() and int(start) > 1:
            bullet["start_at"] = int(start)
    elif name == "buBlip":
        bullet["char"] = "•"
    else:  # buNone
        return None
    color_el = _first_child(sources, ("buClr", "buClrTx"))
    if color_el is not None and etree.QName(color_el).localname == "buClr":
        color = _color(color_el, theme)
        if color:
            bullet["color"] = color
    size_el = _first_child(sources, ("buSzPct",))
    if size_el is not None:
        try:
            ratio = int(size_el.get("val", "100000")) / 100000
            if 0 < ratio <= 4 and abs(ratio - 1) > 0.001:
                bullet["size"] = round(ratio, 3)
        except ValueError:
            pass
    return bullet


def _xml_lines(paragraph) -> list[str]:
    """The paragraph's text split at its soft line breaks (a:br)."""
    lines = [""]
    for child in paragraph:
        name = etree.QName(child).localname
        if name in ("r", "fld"):
            lines[-1] += child.findtext("a:t", default="", namespaces=NS)
        elif name == "br":
            lines.append("")
    return lines


def _split_lines(runs: list[dict]) -> Optional[list[list[dict]]]:
    lines: list[list[dict]] = [[]]
    for run in runs:
        if not isinstance(run, dict) or run.get("type") not in (None, "text") or not isinstance(run.get("text"), str):
            return None
        for i, part in enumerate(run["text"].split("\n")):
            if i:
                lines.append([])
            lines[-1].append({**run, "text": part})
    return lines


def _join_lines(lines: list[list[dict]]) -> list[dict]:
    runs: list[dict] = []
    for i, line in enumerate(lines):
        pieces = [dict(run) for run in line] or [{"text": ""}]
        if i:
            pieces[0]["text"] = "\n" + pieces[0]["text"]
        for piece in pieces:
            if runs and runs[-1].get("font") == piece.get("font"):
                runs[-1]["text"] += piece["text"]
            elif piece["text"] or not runs:
                runs.append(piece)
            else:
                continue
    return [run for run in runs if run["text"] or len(runs) == 1]


def _strip_prefix(line: list[dict], count: int) -> list[dict]:
    out = []
    for run in line:
        text = run["text"]
        if count > 0:
            cut = min(count, len(text))
            text, count = text[cut:], count - cut
        out.append({**run, "text": text})
    return out


def _normalize(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\t", " ").rstrip()


def _line_font_px(line: list[dict], element: dict) -> float:
    base = element.get("font") if isinstance(element.get("font"), dict) else {}
    for run in line:
        size = _num((run.get("font") or {}).get("size"))
        if size:
            return size
    return _num(base.get("size")) or 18.0


def _fix_paragraphs(element: dict, shape: _Shape, scale: float) -> None:
    """Per-paragraph alignment, spacing, indent and bullets from the PowerPoint paragraphs.

    The converter's runs (with their resolved fonts) are kept: they are matched line by line
    against the XML text, and a bullet the converter wrote into the text is removed. Anything
    that does not line up leaves the element as it was.
    """
    body = shape.el.find("p:txBody", NS)
    if body is None or element.get("paragraphs") is not None:
        return
    lines = _split_lines(element.get("runs") or [])
    if lines is None:
        return
    symbols = _symbol_map(shape)
    xml_paragraphs = body.findall("a:p", NS)
    expected: list[tuple[int, int, str]] = []  # (paragraph index, line in paragraph, text)
    for p_index, paragraph in enumerate(xml_paragraphs):
        for l_index, text in enumerate(_xml_lines(paragraph)):
            for ch, rep in symbols.items():
                text = text.replace(ch, rep)
            expected.append((p_index, l_index, text))
    # The converter drops empty paragraphs at the start or end of a text box. Leading ones push
    # the text down (often to leave room for a picture above it), so they are put back.
    leading = 0
    while len(expected) > len(lines) + leading and expected[leading][2].strip() == "":
        leading += 1
    if not leading and expected and expected[0][1] > 0:
        # a dropped leading soft break: the line opens its paragraph
        expected[0] = (expected[0][0], 0, expected[0][2])
    while len(expected) > len(lines) + leading and expected[-1][2].strip() == "" and expected[-1][1] == 0:
        expected.pop()
    if len(expected) != len(lines) + leading:
        return
    converted_lines = lines
    if leading:
        if not lines[0]:
            return
        # Empty lines in the font of the text they push down, not the element default.
        lines = [[{**lines[0][0], "text": ""}] for _ in range(leading)] + lines

    element_align = (element.get("alignment") or {}).get("horizontal") if isinstance(element.get("alignment"), dict) else None
    paragraphs: list[dict] = []
    new_lines: list[list[dict]] = []
    meaningful = False
    for (p_index, l_index, xml_text), line in zip(expected, lines):
        converted = "".join(run["text"] for run in line)
        want, got = _normalize(xml_text), _normalize(converted)
        prefix = 0
        if got != want:
            # The converter writes a paragraph's bullet into the text ("• ", "q "): drop it.
            if want and got.endswith(want):
                head = got[: len(got) - len(want)]
                if len(head.strip()) > 4 or not head[-1:].isspace():
                    return
                prefix = len(head)
            elif not want and len(got.strip()) <= 4:
                prefix = len(converted)
            else:
                return
        new_lines.append(_strip_prefix(line, prefix) if prefix else line)
        if l_index > 0:
            paragraphs.append({"continues": True})
            continue
        paragraph = xml_paragraphs[p_index]
        p_pr = paragraph.find("a:pPr", NS)
        level = int(p_pr.get("lvl", "0")) if p_pr is not None and p_pr.get("lvl", "0").isdigit() else 0
        sources = _level_sources(shape, paragraph, level)
        props: dict[str, Any] = {}
        align = _ALIGN.get(_first_attr(sources, "algn") or "l", "left")
        props["alignment"] = align
        if align != (element_align or "left"):
            meaningful = True
        indent = _emu_attr(sources, "marL", scale)
        first_line = _emu_attr(sources, "indent", scale)
        bullet = _bullet(sources, shape.theme)
        font_px = _line_font_px(line, element)
        if bullet:
            props["bullet"] = bullet
        if indent:
            props["indent"] = indent
        if first_line:
            props["first_line"] = first_line
        # PowerPoint ignores the space before the first paragraph of a text box.
        before = _spacing(sources, "spcBef", font_px, scale) if paragraphs else None
        after = _spacing(sources, "spcAft", font_px, scale)
        if before:
            props["space_before"] = before
        if after:
            props["space_after"] = after
        if bullet or indent or first_line or before or after:
            meaningful = True
        paragraphs.append(props)
    if not meaningful and new_lines == converted_lines:
        return
    element["runs"] = _join_lines(new_lines)
    if meaningful:
        element["paragraphs"] = paragraphs


# --------------------------------------------------------------------------------------------
# Matching and driver


def _match(element: dict, shapes: list[_Shape]) -> Optional[_Shape]:
    box = _element_box(element)
    name = element.get("name")
    if isinstance(name, str) and name:
        named = [s for s in shapes if s.name == name]
        if not named:
            return None
        return min(named, key=lambda s: _box_distance(s.box, box))
    # Unnamed: the converter's fill polygon for a shape; match by exact box.
    if element.get("type") != "vector" or box is None:
        return None
    for shape in shapes:
        if not shape.used and shape.prst and abs(shape.rot) <= 0.01 and _same_box(shape.box, box):
            shape.used = True
            return shape
    return None


def _improve_element(element: dict, shape: _Shape, scale: float) -> dict:
    element = copy.deepcopy(element)
    kind = element.get("type")
    if kind == "vector":
        _fix_line_style(element, shape, scale)
        if shape.prst in ("bentConnector2", "bentConnector3"):
            _fix_elbow(element, shape)
        else:
            _fix_geometry(element, shape)
        _fix_markers(element, shape)
    elif kind == "text":
        _fix_text_color(element, shape)
        _fix_symbols(element, shape)
        _fix_paragraphs(element, shape, scale)
        _fix_text_box(element, shape, scale)
    return element


_CONTAINER_PRESETS = ("rect", "roundRect", "flowChartAlternateProcess")


def _container(vector: dict, text: dict) -> Optional[dict]:
    """One container for a rectangle-like shape and its text, or None when it cannot hold both."""
    box = _element_box(vector)
    text_box = _element_box(text)
    if box is None or text_box is None or len(vector.get("points") or []) != 4:
        return None
    # A container has no opacity of its own; such shapes stay as they are.
    if vector.get("opacity") not in (None, 1, 1.0) or vector.get("curve"):
        return None
    x, y, w, h = box
    tx, ty, tw, th = text_box
    padding = {
        "top": round(ty - y, 2),
        "right": round(x + w - (tx + tw), 2),
        "bottom": round(y + h - (ty + th), 2),
        "left": round(tx - x, 2),
    }
    if any(value < -_TOLERANCE for value in padding.values()):
        return None
    padding = {key: max(0.0, value) for key, value in padding.items()}
    alignment = text.get("alignment") if isinstance(text.get("alignment"), dict) else {}
    child = {key: value for key, value in text.items() if key not in ("position", "size")}
    # The text fills the card's content box and keeps its own anchor: a flow child without a
    # size is drawn one line wide by the export renderer, and has no box for presenter placement.
    child["size"] = {
        "width": round(max(1.0, w - padding["left"] - padding["right"]), 2),
        "height": round(max(1.0, h - padding["top"] - padding["bottom"]), 2),
    }
    container: dict[str, Any] = {
        "type": "container",
        "position": {"x": round(x, 2), "y": round(y, 2)},
        "size": {"width": round(w, 2), "height": round(h, 2)},
        "padding": padding,
        "alignment": {
            "horizontal": alignment.get("horizontal") or "left",
            "vertical": alignment.get("vertical") or "top",
        },
        "child": child,
    }
    for key in ("fill", "stroke", "shadow"):
        if vector.get(key):
            container[key] = vector[key]
    radii = vector.get("corner_radii")
    if isinstance(radii, list) and radii:
        radius = _num(radii[0]) or 0.0
        container["border_radius"] = {"tl": radius, "tr": radius, "br": radius, "bl": radius}
    return container


def _merge_shape_text(elements: list, matched: list[Optional[_Shape]]) -> list:
    """A rectangle-like shape directly followed by its own text becomes one container."""
    out: list = []
    index = 0
    while index < len(elements):
        element, shape = elements[index], matched[index]
        following = elements[index + 1] if index + 1 < len(elements) else None
        if (
            shape is not None
            and isinstance(element, dict)
            and element.get("type") == "vector"
            and element.get("closed") is not False
            and shape.prst in _CONTAINER_PRESETS
            and abs(shape.rot) <= 0.01
            and not shape.flip_h
            and not shape.flip_v
            and isinstance(following, dict)
            and following.get("type") == "text"
            and matched[index + 1] is shape
        ):
            container = _container(element, following)
            if container is not None:
                out.append(container)
                index += 2
                continue
        out.append(element)
        index += 1
    return out


# PowerPoint line spacing (a:lnSpc/a:spcPct, which the converter copies as a ratio) is a share
# of single spacing, about 1.2 em; CSS line-height is in em.
_SINGLE_LINE_EM = 1.2


def _css_line_heights(element: Any, seen: Optional[set[int]] = None) -> None:
    """Convert every converter line_height in the element tree, each font dict once."""
    seen = set() if seen is None else seen
    if isinstance(element, list):
        for item in element:
            _css_line_heights(item, seen)
        return
    if not isinstance(element, dict):
        return
    for key, value in element.items():
        if key == "font" and isinstance(value, dict):
            if id(value) not in seen and _num(value.get("line_height")) is not None:
                seen.add(id(value))
                value["line_height"] = round(value["line_height"] * _SINGLE_LINE_EM, 3)
        elif key in ("runs", "child", "children", "elements"):
            _css_line_heights(value, seen)


def _lower_strut(element: Any) -> None:
    """Lower an element font size that every visible run overrides to the smallest run size.

    In HTML the element font size sets every line's minimum height, so a title with a large
    first line and smaller wrapped lines would space the small lines as if they were large.
    PowerPoint sizes each line by its own text. Runs that rely on the element size keep it.
    """
    if not isinstance(element, dict):
        return
    for key in ("child", "children", "elements"):
        nested = element.get(key)
        for item in nested if isinstance(nested, list) else [nested]:
            _lower_strut(item)
    font, runs = element.get("font"), element.get("runs")
    if element.get("type") != "text" or not isinstance(font, dict) or not isinstance(runs, list):
        return
    base = _num(font.get("size"))
    sizes = []
    for run in runs:
        if not isinstance(run, dict) or not isinstance(run.get("text"), str):
            return
        if not run["text"].strip():
            continue
        size = _num((run.get("font") or {}).get("size")) if isinstance(run.get("font"), dict) else None
        if size is None:
            return
        sizes.append(size)
    if base is not None and sizes and min(sizes) < base:
        element["font"] = {**font, "size": min(sizes)}


def _slide_parts(package: _Package) -> list[str]:
    presentation = package.xml("ppt/presentation.xml")
    rels = package.rels("ppt/presentation.xml")
    parts = []
    for sld_id in presentation.findall("p:sldIdLst/p:sldId", NS):
        rel = rels.get(sld_id.get(f"{{{_R}}}id", ""))
        if rel:
            parts.append(rel[1])
    return parts


def _improve_slide(package: _Package, slide_part: str, layout: dict, scale: float) -> dict:
    layout_part = package.related(slide_part, "slideLayout")
    master_part = package.related(layout_part, "slideMaster") if layout_part else None
    if not master_part:
        return layout
    theme = _load_theme(package, master_part)
    slide_tree = package.xml(slide_part)
    layout_tree = package.xml(layout_part)
    master_tree = package.xml(master_part)
    shapes = (
        _shapes(package, slide_tree, [layout_tree, master_tree], theme, scale)
        + _shapes(package, layout_tree, [master_tree], theme, scale)
        + _shapes(package, master_tree, [], theme, scale)
    )
    styles = _TextStyles(
        title=master_tree.find("p:txStyles/p:titleStyle", NS),
        body=master_tree.find("p:txStyles/p:bodyStyle", NS),
        other=master_tree.find("p:txStyles/p:otherStyle", NS),
        default=package.xml("ppt/presentation.xml").find("p:defaultTextStyle", NS),
        **_theme_text_defaults(package, master_part),
    )
    for shape in shapes:
        shape.styles = styles
    elements = []
    matched: list[Optional[_Shape]] = []
    for element in layout.get("elements") or []:
        element = copy.deepcopy(element)
        _css_line_heights(element)
        _lower_strut(element)
        shape = _match(element, shapes) if isinstance(element, dict) else None
        elements.append(_improve_element(element, shape, scale) if shape else element)
        matched.append(shape)
    return {**layout, "elements": _merge_shape_text(elements, matched)}


def _inherited_xfrm(ph, level_chain: list):
    for i, parent_tree in enumerate(level_chain):
        parent = _find_placeholder(parent_tree, ph, by_idx=i == 0)
        xfrm = _xfrm(parent) if parent is not None else None
        if xfrm is not None and xfrm.find("a:off", NS) is not None and xfrm.find("a:ext", NS) is not None:
            return xfrm
    return None


def _position_placeholders(package: _Package, slide_part: str) -> Optional[bytes]:
    """The slide XML with inherited positions written into its placeholders, or None.

    Covers text placeholders with text and picture placeholders holding an image (a ``p:pic``
    with an empty ``p:spPr``, which the converter otherwise emits as a 0×0 image at 0,0).
    """
    layout_part = package.related(slide_part, "slideLayout")
    master_part = package.related(layout_part, "slideMaster") if layout_part else None
    if not master_part:
        return None
    level_chain = [package.xml(layout_part), package.xml(master_part)]
    slide = etree.fromstring(package._archive.read(slide_part))  # a copy to change
    sp_tree = slide.find("p:cSld/p:spTree", NS)
    changed = False
    shapes = (
        [*sp_tree.findall("p:sp", NS), *sp_tree.findall("p:pic", NS)]
        if sp_tree is not None
        else []
    )
    for sp in shapes:
        ph, sp_pr = _ph(sp), sp.find("p:spPr", NS)
        if ph is None or sp_pr is None or _xfrm(sp) is not None:
            continue
        if etree.QName(sp).localname == "pic":
            if sp.find("p:blipFill/a:blip", NS) is None:
                continue
        elif not "".join(sp.itertext()).strip() or sp.find("p:txBody", NS) is None:
            continue
        xfrm = _inherited_xfrm(ph, level_chain)
        if xfrm is not None:
            sp_pr.insert(0, copy.deepcopy(xfrm))
            changed = True
    if not changed:
        return None
    return etree.tostring(slide, xml_declaration=True, encoding="UTF-8", standalone=True)


def with_placeholder_positions(pptx_path: str, target_path: str) -> bool:
    """Write a copy of the deck whose text placeholders carry their inherited position.

    The converter drops a placeholder that takes its position from the slide layout or master
    (an empty ``p:spPr``), and with it the slide's body text. Returns False, writing nothing, when
    no slide needs it or the deck cannot be read. Never raises.
    """
    try:
        with zipfile.ZipFile(pptx_path) as archive:
            package = _Package(archive)
            patched = {}
            for slide_part in _slide_parts(package):
                try:
                    data = _position_placeholders(package, slide_part)
                except Exception:
                    LOGGER.exception("[presentation.import] fidelity: placeholders of %s left as is", slide_part)
                    continue
                if data is not None:
                    patched[slide_part] = data
            if not patched:
                return False
            with zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as out:
                for item in archive.infolist():
                    out.writestr(item, patched.get(item.filename) or archive.read(item.filename))
        return True
    except Exception:
        LOGGER.exception("[presentation.import] fidelity: cannot position placeholders of %s", pptx_path)
        try:
            os.remove(target_path)
        except OSError:
            pass
        return False


def improve_imported_layouts(pptx_path: str, layouts: list[dict], width: float) -> list[dict]:
    """Converter layouts with dropped PowerPoint features restored. Never raises.

    `width` is the converter's canvas width in px (its unit is slide width / `width` EMU).
    """
    try:
        archive = zipfile.ZipFile(pptx_path)
    except (OSError, zipfile.BadZipFile):
        LOGGER.exception("[presentation.import] fidelity: cannot open %s", pptx_path)
        return layouts
    with archive:
        package = _Package(archive)
        try:
            size = package.xml("ppt/presentation.xml").find("p:sldSz", NS)
            scale = float(width) / int(size.get("cx"))
            slide_parts = _slide_parts(package)
        except Exception:
            LOGGER.exception("[presentation.import] fidelity: unreadable deck %s", pptx_path)
            return layouts
        out = []
        for index, layout in enumerate(layouts):
            match = _SLIDE_ID.match(str(layout.get("id", "")))
            number = int(match.group(1)) if match else index + 1
            if not 1 <= number <= len(slide_parts):
                out.append(layout)
                continue
            try:
                out.append(_improve_slide(package, slide_parts[number - 1], layout, scale))
            except Exception:
                LOGGER.exception(
                    "[presentation.import] fidelity: slide %s left as converted", layout.get("id")
                )
                out.append(layout)
        return out
