"""Build the browser's exposure sheet directly from the offline renderer."""

import json
from dataclasses import asdict
from pathlib import Path
from shutil import copyfile

from fontTools import subset
from fontTools.ttLib import TTFont

from bossfx.letters import TITLE, SUBTITLE, INK, title_layout
from bossfx.stars import events
from bossfx.timeline import FPS, START, END, ORIGIN, sample

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".work/web"
DIST = BUILD / "dist"
FONT = ROOT / "node_modules/@fontsource-variable/noto-serif-sc"
SAMPLE = "永恒超验统辖矩阵全域监护者寒霜之主的守望者星海深渊虚空裁决终末时光暗夜风暴神灵"


def build():
    DIST.mkdir(parents=True, exist_ok=True)
    frames = []
    for n in range(START, END):
        frame = asdict(sample(n))
        frames.append({k: round(v, 6) if isinstance(v, float) else v for k, v in frame.items()})
    state = dict(
        fps=FPS, start=START, end=END, origin=ORIGIN, frames=frames,
        stars=events(), title=TITLE, subtitle=SUBTITLE, sampleGlyphs=SAMPLE,
        lettering=[[INK[ch], x] for ch, x in title_layout(TITLE)],
    )
    (BUILD / "sheet.json").write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
    # Preload only sample glyphs. Other Chinese text loads the full SC font on demand.
    source = FONT / "files/noto-serif-sc-chinese-simplified-wght-normal.woff2"
    copyfile(source, DIST / "cjk.woff2")
    target = DIST / "sample.woff2"
    if not target.exists() or target.stat().st_mtime < max(source.stat().st_mtime, Path(__file__).stat().st_mtime):
        # Preserve the source timestamp so identical subsets hash identically.
        font = TTFont(source, recalcTimestamp=False)
        subsetter = subset.Subsetter()
        subsetter.populate(text=SAMPLE)
        subsetter.subset(font)
        font.save(target)
    copyfile(FONT / "LICENSE", DIST / "OFL.txt")


if __name__ == "__main__":
    build()
