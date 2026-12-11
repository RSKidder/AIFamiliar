"""Drawing a Familiar: pre-rendered frames, or layered SVG animated live.

SVG identities are written by Claude during the identity interview, so the SVG
is treated as untrusted data: it is parsed, reduced to an allowlist of shape
and paint elements, and stripped of scripts, event handlers, entities and any
reference that points outside the file before Qt ever sees it.
"""
import math
import re
import xml.etree.ElementTree as ET

from PySide6.QtCore import QByteArray, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer

SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "{http://www.w3.org/1999/xlink}href"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

ALLOWED = {
    "svg", "g", "defs", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon",
    "linearGradient", "radialGradient", "stop", "use", "title", "desc",
}
MAX_SVG_BYTES = 200_000
MOTIONS = {"sway", "bob", "pulse", "spin", "twinkle", "drift", "none"}


class ArtError(ValueError):
    pass


def _local(tag):
    return tag.split("}", 1)[-1]


def sanitize_svg(text: str) -> str:
    if len(text.encode("utf-8")) > MAX_SVG_BYTES:
        raise ArtError(f"the SVG is larger than {MAX_SVG_BYTES // 1000} KB")
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise ArtError("the SVG may not contain DOCTYPE or ENTITY declarations")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ArtError(f"the SVG is not well-formed XML: {e}") from e
    if _local(root.tag) != "svg":
        raise ArtError("the root element must be <svg>")

    def clean(el):
        for child in list(el):
            if _local(child.tag) not in ALLOWED:
                el.remove(child)
                continue
            clean(child)
        for attr in list(el.attrib):
            name, value = _local(attr).lower(), el.attrib[attr]
            if name.startswith("on") or name in ("style",) and re.search(r"url\(\s*['\"]?(?!#)", value):
                del el.attrib[attr]
            elif name == "href" and not value.startswith("#"):
                del el.attrib[attr]
            elif "url(" in value and re.search(r"url\(\s*['\"]?(?!#)", value):
                del el.attrib[attr]

    clean(root)
    if not root.get("viewBox"):
        raise ArtError("the <svg> element needs a viewBox")
    return ET.tostring(root, encoding="unicode")


def split_layers(svg_text: str):
    """Top-level <g id=...> groups become separately animated layers. Anything
    else at the top level becomes a static 'base' layer. <defs> go with every
    layer so gradients still resolve."""
    root = ET.fromstring(svg_text)
    defs = [c for c in root if _local(c.tag) == "defs"]
    layers, base = [], []
    for child in root:
        tag = _local(child.tag)
        if tag == "defs":
            continue
        if tag == "g" and child.get("id"):
            layers.append((child.get("id"), [child]))
        else:
            base.append(child)
    if base:
        layers.insert(0, ("base", base))
    docs = []
    for lid, elements in layers:
        doc = ET.Element(root.tag, dict(root.attrib))
        for d in defs + elements:
            doc.append(d)
        docs.append((lid, ET.tostring(doc, encoding="unicode")))
    return docs


def render_svg(svg_text: str, size: int) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    if not renderer.isValid():
        raise ArtError("Qt could not render the SVG")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.setAspectRatioMode(Qt.KeepAspectRatio)
    renderer.render(p, QRectF(0, 0, size, size))
    p.end()
    return pm


class FramesSprite:
    """A loop of pre-rendered PNG frames (the dandelion)."""

    def __init__(self, identity, size):
        self.identity = identity
        self.frames = []
        for path in identity.frame_paths():
            pm = QPixmap(path)
            self.frames.append(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if not self.frames:
            raise ArtError("no animation frames found")

    def paint(self, p, rect, phase, level):
        p.drawPixmap(rect.topLeft(), self.frames[int(phase) % len(self.frames)])

    def icon(self, size=256):
        src = QPixmap(self.identity.frame_paths()[0])
        x, y, w, h = self.identity.animation.get("icon_crop", [0, 0, 1, 1])
        head = src.copy(QRect(int(x * src.width()), int(y * src.height()), int(w * src.width()), int(h * src.height())))
        return head.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class SvgSprite:
    """Layered SVG, each layer moved by a simple motion (sway, bob, pulse...)."""

    def __init__(self, svg_text, layer_specs, size, dpr=2.0):
        self.svg = sanitize_svg(svg_text)
        self.size = size
        specs = {s.get("id"): s for s in layer_specs or []}
        self.layers = []
        px = int(size * dpr)
        for lid, doc in split_layers(self.svg):
            pm = render_svg(doc, px)
            pm.setDevicePixelRatio(dpr)
            spec = specs.get(lid, {})
            motion = spec.get("motion", "none")
            self.layers.append({
                "pm": pm,
                "motion": motion if motion in MOTIONS else "none",
                "amount": float(spec.get("amount", 0) or 0),
                "period": max(0.5, min(60.0, float(spec.get("period", 4) or 4))),
                "pivot": (float(spec.get("pivot_x", 0.5)), float(spec.get("pivot_y", 0.5))),
                "reacts": bool(spec.get("reacts", False)),
                "offset": (hash(lid) % 100) / 100.0,
            })

    def paint(self, p, rect, phase, level):
        t = phase / 30.0  # the window ticks ~30 times a second at normal speed
        for L in self.layers:
            p.save()
            cx = rect.left() + rect.width() * L["pivot"][0]
            cy = rect.top() + rect.height() * L["pivot"][1]
            w = 2 * math.pi * (t / L["period"] + L["offset"])
            a, m = L["amount"], L["motion"]
            opacity = 1.0
            p.translate(cx, cy)
            if m == "sway":
                p.rotate(max(-25.0, min(25.0, a)) * math.sin(w))
            elif m == "spin":
                p.rotate(360.0 * (t / L["period"] + L["offset"]))
            elif m == "bob":
                p.translate(0, rect.height() * max(-0.1, min(0.1, a / 100)) * math.sin(w))
            elif m == "pulse":
                s = 1 + max(0.0, min(0.15, a)) * math.sin(w)
                p.scale(s, s)
            elif m == "twinkle":
                opacity = 1 - max(0.0, min(1.0, a)) * (0.5 + 0.5 * math.sin(w))
            elif m == "drift":
                f = (t / L["period"] + L["offset"]) % 1.0
                d = rect.width() * max(0.0, min(0.3, a / 100)) * f
                p.translate(d, -d * 0.6)
                opacity = 1 - f
            if L["reacts"] and level > 0.01:
                s = 1 + 0.08 * level
                p.scale(s, s)
            p.translate(-cx, -cy)
            p.setOpacity(p.opacity() * opacity)
            p.drawPixmap(rect.topLeft(), L["pm"])
            p.restore()

    def icon(self, size=256):
        return render_svg(self.svg, size)


def make_sprite(identity, size):
    anim = identity.animation
    if anim.get("type") == "svg":
        with open(identity.path(anim["svg"]), encoding="utf-8") as f:
            return SvgSprite(f.read(), anim.get("layers", []), size)
    return FramesSprite(identity, size)


def render_portrait(sprite, glow_hex, size=1024):
    """A still portrait on a night background, for the reveal and the README."""
    pm = QPixmap(size, size)
    pm.fill(QColor("#1c1a2b"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(glow_hex)
    g = QRadialGradient(QPointF(size / 2, size / 2), size * 0.42)
    c0 = QColor(c)
    c0.setAlphaF(0.35)
    c1 = QColor(c)
    c1.setAlphaF(0.0)
    g.setColorAt(0, c0)
    g.setColorAt(1, c1)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRect(0, 0, size, size)
    art = sprite.icon(int(size * 0.8))
    p.drawPixmap(int(size * 0.1), int(size * 0.1), art)
    p.end()
    return pm
