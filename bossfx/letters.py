"""Lettering reconstructed in title coordinates from the two inverted exposures.
Paths describe ink only. All glints, refractions, bloom and wipes are separate.
"""

from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

import cv2 as cv
import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.svgLib.path import parse_path
from PIL import Image, ImageDraw, ImageFont

TITLE = "Matrix of Eternally Transcendent Algorithms"
SUBTITLE = "Totalitarian Regulatory Overseer Network"
# The top of the caps is 31, baseline 178, x-height starts at 73.
# x is local to each glyph, y is relative to 540 in the 1080p master.
INK = {
    "M": "M0 31 H23 L34 116 L45 31 H68 L65 36 V168 L51 184 V76 L39 166 L30 178 L16 76 V167 L2 183 V36 Z",
    "a": (
        "M1 87 L17 73 Q26 70 36 85 V171 L40 177 H24 V167 L12 178 Q5 181 0 172 V128 Q0 120 13 116 L24 111 V86 Q18 74 12 82 L11 101 L1 107 Z "
        "M24 115 Q13 118 12 126 V163 Q15 174 24 163 Z"
    ),
    "t": "M7 53 L19 44 V73 H29 L25 81 H19 V166 L23 169 L31 158 L31 162 L18 178 L7 169 V81 L0 80 L7 73 Z",
    "r": "M0 78 L15 68 V83 L27 73 Q32 74 35 80 V99 L27 109 V89 Q23 79 15 88 V166 L3 178 V82 Z",
    "i": "M0 79 L17 70 V164 L5 176 V83 Z M4 61 Q11 49 17 61 Q11 72 4 61 Z",
    "x": "M0 74 H19 L17 78 L25 107 L34 79 L31 74 H48 L42 79 L29 120 L43 172 L47 177 H30 L32 172 L22 139 L12 172 L15 177 H0 L5 171 L18 126 L5 79 Z",
    "o": (
        "M19 62 L22 71 Q38 78 38 87 V163 Q38 172 23 179 L19 190 L15 179 Q0 172 0 164 V88 Q0 79 16 71 Z "
        "M19 78 L12 84 V167 L19 173 L26 167 V84 Z"
    ),
    "f": "M0 82 L7 73 V47 L17 31 Q23 29 31 36 L28 48 L24 41 Q19 38 19 45 V73 L33 74 L31 86 L28 81 H19 V173 L7 189 V81 L0 86 Z",
    "E": "M1 31 H53 V48 L47 38 H20 V100 H34 L39 90 V116 L34 105 H20 V170 H47 L53 159 V178 H0 L6 172 V36 Z",
    "e": (
        "M0 87 L16 73 Q26 71 35 85 V113 L12 120 V164 Q16 176 24 166 V153 L34 146 V160 L21 177 Q10 182 0 165 Z "
        "M12 83 Q16 74 24 84 V113 L12 117 Z"
    ),
    "n": "M0 81 L14 71 V83 L27 73 Q33 72 38 82 V169 L26 178 V87 Q22 78 14 89 V169 L2 179 V84 Z",
    "l": "M0 39 L15 26 V169 L4 179 V43 Z",
    "y": "M0 74 H17 L14 79 L22 136 L32 80 L29 74 H45 L41 79 L25 180 Q20 198 4 215 Q16 194 15 174 L3 79 Z",
    "T": "M0 31 H50 V47 L44 38 H32 V166 L19 187 V38 H6 L0 46 Z",
    "s": "M0 86 Q4 72 18 72 Q29 72 36 85 V101 L24 106 V85 Q18 72 11 84 V119 L36 125 V166 Q30 178 18 178 Q7 178 0 167 V154 L11 147 V165 L18 172 L24 166 V128 L0 121 Z",
    "c": "M0 87 L15 73 Q27 71 35 86 V101 L24 106 V86 Q18 74 12 82 V165 Q17 176 24 166 V154 L34 146 V160 L19 178 Q6 179 0 164 Z",
    "d": "M21 38 L36 26 V170 L40 177 H24 V168 L12 178 Q3 178 0 166 V89 L12 73 L24 82 V42 Z M12 86 V164 Q16 174 24 162 V87 Q15 77 12 86 Z",
    "A": "M23 47 L39 35 L62 170 L71 179 H43 L49 173 L42 138 H20 L14 172 L21 179 H0 L7 171 L27 52 Z M21 132 H41 L31 64 Z",
    "g": "M0 86 L10 73 L24 81 V73 L36 80 V193 L15 214 L0 202 L5 194 L19 206 L24 201 V168 L11 178 Q4 179 0 168 Z M12 86 V164 Q16 174 24 163 V87 Q15 75 12 86 Z",
    "h": "M0 38 L15 26 V83 L28 72 Q34 72 39 81 V169 L26 179 V87 Q23 78 15 89 V170 L2 180 V41 Z",
    "m": "M0 81 L15 71 V83 L29 72 L37 83 L50 72 Q58 74 61 84 V168 L49 178 V87 Q46 79 38 89 V169 L26 178 V87 Q22 78 15 89 V169 L2 179 V84 Z",
}
# Left bearings are calibrated per occurrence, including the original kerning.
BEARINGS = [
    39,
    116,
    159.5,
    197,
    237,
    262,
    351,
    395,
    466.5,
    525.5,
    562,
    606,
    648.5,
    698,
    744,
    770,
    793,
    878,
    931.5,
    974,
    1020,
    1065.5,
    1111,
    1152.5,
    1195.5,
    1244,
    1290.5,
    1333.5,
    1379,
    1435,
    1506.5,
    1535,
    1581.5,
    1628.5,
    1666,
    1690.5,
    1726,
    1774,
    1844,
]
assert len(BEARINGS) == len(TITLE.replace(" ", ""))


class _Polygons(BasePen):
    def __init__(self):
        super().__init__(None)
        self.paths = []

    def _moveTo(self, p):
        self.paths.append([p])

    def _lineTo(self, p):
        self.paths[-1].append(p)

    def _qCurveToOne(self, p1, p2):
        a = np.array(self._getCurrentPoint())
        b, c = np.array(p1), np.array(p2)
        for s in np.arange(1, 11) * 0.1:
            self.paths[-1].append(a * (1 - s) ** 2 + 2 * b * s * (1 - s) + c * s * s)


@lru_cache(maxsize=256)
def shape(ch):
    pen = _Polygons()
    parse_path(INK[ch], pen)
    return tuple(np.array(pts, np.float32) for pts in pen.paths)


def choose_font(text, font=None):
    if font:
        return str(font)
    candidates = (
        [
            "C:/Windows/Fonts/STZHONGS.TTF",
            "C:/Windows/Fonts/msyhbd.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        ]
        if any(ord(c) > 255 for c in text)
        else [
            "C:/Windows/Fonts/cambriab.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return path
    raise RuntimeError("未找到适用字体，请用 --font 指定本机的字体文件")


def typeset(text, font=None, height=150, max_width=1842, stretch=1.0, fit=False, *, em=256):
    fnt = ImageFont.truetype(choose_font(text, font), em)
    x0, y0, x1, y1 = fnt.getbbox(text)
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    im = Image.new("L", (w, h))
    ImageDraw.Draw(im).text((-x0, -y0), text, fill=255, font=fnt)
    width = round(min(max_width, w * height / h * stretch))
    if fit:
        width = max_width
    return cv.resize(np.asarray(im), (max(1, width), height), interpolation=cv.INTER_LANCZOS4)


def title_layout(text):
    if text == TITLE:
        return list(zip(text.replace(" ", ""), BEARINGS))
    if any(c not in INK and c != " " for c in text):
        return None
    pos, nodes = 0, []
    for ch in text:
        if ch == " ":
            pos += 25
            continue
        nodes.append((ch, pos))
        pos += max(p[:, 0].max() for p in shape(ch)) + 6
    if not nodes:
        return []
    return [(ch, x - (pos - 6) / 2 + 960) for ch, x in nodes]


def title_mask(text=TITLE, font=None, sample=3):
    """Supersampled reference plane, 1920 x 240 at 1x, anchored at (960,660)."""
    buf = np.zeros((240 * sample, 1920 * sample), np.uint8)
    nodes = title_layout(text) if not font else None
    if nodes is not None:
        ratio = min(1.0, 921.0 / max(1, 960 - nodes[0][1])) if nodes else 1.0
        for ch, x in nodes:
            paths = []
            for poly in shape(ch):
                p = poly.copy()
                p[:, 0] = 960 + (p[:, 0] + x - 960) * ratio
                paths.append(np.round(p * (sample * 8) - 4).astype(np.int32))
            cv.fillPoly(buf, paths, 255, lineType=cv.LINE_AA, shift=3)
    elif text.strip():
        # Limit natural width for short titles and only compress long ones.
        custom = typeset(
            text,
            font,
            150 * sample,
            1842 * sample,
            0.96 if any(ord(c) > 255 for c in text) else 0.66,
            em=256 if sample <= 3 else 180 * sample,
        )
        start = (buf.shape[1] - custom.shape[1]) // 2
        buf[31 * sample : 181 * sample, start : start + custom.shape[1]] = custom
    return buf


def small_ink(path, scale, sharpness):
    """Keep the measured HD mattes and draw new optical-size outlines at UHD."""
    if scale > 1:
        from .smalltype import render

        return render(path.name == "caption.png", scale, sharpness)
    matte = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
    if matte is None:
        raise FileNotFoundError(path)
    a = matte.astype("f") / 255.0
    if sharpness:
        # Tighten the transition about the half-coverage contour without
        # extending bright fringes into otherwise transparent pixels.
        a = (a - 0.5) * (1.0 + 0.66 * sharpness) + 0.5
    return np.clip(a, 0.0, 1.0)


def write_svg(path):
    tags = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 240" fill="white" fill-rule="evenodd"><title>{escape(TITLE)}</title>'
    ]
    for ch, x in title_layout(TITLE):
        tags.append(f'  <path transform="translate({x},0)" d="{INK[ch]}"/>')
    Path(path).write_text("\n".join(tags + ["</svg>"]), encoding="utf-8")
